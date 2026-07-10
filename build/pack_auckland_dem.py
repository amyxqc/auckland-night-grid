#!/usr/bin/env python
"""Terrain-aware variant of pack_auckland.py: same packing scheme, plus
Copernicus GLO-30 DEM sampling so the city sits on real Auckland relief.

Additions over pack_auckland.py:
- DEM (auckland_dem.tif, EPSG:4326) is reprojected onto a regular 30 m NZTM
  (EPSG:2193) grid; all elevation sampling is then pure bilinear array math.
- bBase  : Float32 per building — ground elevation (m) sampled at the centroid.
- rElev  : Int16 decimeters per packed road vertex (post-dedupe/subdivision).
- rTier  : Uint8 per polyline — 2 motorway/trunk/primary, 1 secondary/tertiary,
           0 local (from auckland_roads_hwy.geojson's `highway` tag).
- tElev  : Int16 decimeters terrain grid (row-major, row 0 = north) with grid
           placement in meta so the viewer can build a terrain mesh.

Output: auckland-scifi-terrain.html via build/template_dem.html.
"""
import base64
import json
import math
import re
import sys
import numpy as np
import geopandas as gpd
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
from shapely.geometry.polygon import orient

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
DATA = f"{ROOT}/datasets"
VENDOR = f"{ROOT}/build/vendor/package"
SCALE = 10  # decimeters
I16MIN, I16MAX = -32768, 32767
DEM_RES = 15.0  # m packing grid (source: council 2024 LiDAR DEM at 8 m)
BBOX_4326 = (174.72, -36.90, 174.82, -36.82)   # study area, for bbox-filtered reads

def b64(arr):
    return base64.b64encode(arr.tobytes()).decode("ascii")

TIER2 = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link"}
TIER1 = {"secondary", "secondary_link", "tertiary", "tertiary_link"}

# Unitary Plan ZONE code -> visualization class
# 0 other/road, 1 residential, 2 business, 3 industrial, 4 open space,
# 5 special purpose, 6 coastal/water
ZONE_CLASS = {}
ZONE_CLASS.update({c: 1 for c in (23, 18, 60, 20, 19, 8, 72, 70, 71, 66)})
ZONE_CLASS.update({c: 2 for c in (1, 35, 49, 7, 10, 12, 44, 22)})
ZONE_CLASS.update({c: 3 for c in (5, 17)})
ZONE_CLASS.update({c: 4 for c in (62, 34, 31, 32, 33, 61)})
ZONE_CLASS.update({c: 5 for c in (56, 53, 55, 67, 54, 52, 51, 63, 64)})
ZONE_CLASS.update({c: 6 for c in (59, 39, 45, 30, 40, 37, 41, 25)})

# official ZONE coded-value domain from the Unitary_Plan_Base_Zone FeatureServer
# (Auckland Council Open Data, operative Unitary Plan base zones)
ZONE_NAMES = {
    65: "Ardmore Airport", 66: "Ardmore Airport Residential",
    1: "Business - Business Park Zone", 35: "Business - City Centre Zone",
    49: "Business - General Business Zone", 5: "Business - Heavy Industry Zone",
    17: "Business - Light Industry Zone", 7: "Business - Local Centre Zone",
    10: "Business - Metropolitan Centre Zone", 12: "Business - Mixed Use Zone",
    44: "Business - Neighbourhood Centre Zone", 22: "Business - Town Centre Zone",
    59: "Coastal - Coastal Transition Zone", 39: "Coastal - Defence Zone",
    45: "Coastal - Ferry Terminal Zone", 30: "Coastal - General Coastal Marine Zone",
    40: "Coastal - Marina Zone", 37: "Coastal - Minor Port Zone",
    41: "Coastal - Mooring Zone", 4: "Future Urban Zone",
    43: "Hauraki Gulf Islands", 62: "Open Space - Civic Spaces Zone",
    34: "Open Space - Community Zone", 31: "Open Space - Conservation Zone",
    32: "Open Space - Informal Recreation Zone",
    33: "Open Space - Sport and Active Recreation Zone",
    23: "Residential - Large Lot Zone",
    18: "Residential - Mixed Housing Suburban Zone",
    60: "Residential - Mixed Housing Urban Zone",
    20: "Residential - Rural and Coastal Settlement Zone",
    19: "Residential - Single House Zone",
    8: "Residential - Terrace Housing and Apartment Building Zone",
    27: "Road", 3: "Rural - Countryside Living Zone", 11: "Rural - Mixed Rural Zone",
    46: "Rural - Rural Coastal Zone", 15: "Rural - Rural Conservation Zone",
    16: "Rural - Rural Production Zone", 68: "Rural - Waitakere Foothills Zone",
    69: "Rural - Waitakere Ranges Zone",
    56: "Special Purpose - Airports and Airfields Zone",
    53: "Special Purpose - Cemetery Zone",
    55: "Special Purpose - Healthcare Facility and Hospital Zone",
    67: "Special Purpose - Landfill Zone",
    54: "Special Purpose - Major Recreation Facility Zone",
    52: "Special Purpose - Māori Purpose Zone", 51: "Special Purpose - Quarry Zone",
    63: "Special Purpose - School Zone", 64: "Special Purpose - Tertiary Education Zone",
    26: "Strategic Transport Corridor Zone", 25: "Water",
    70: "Two-Storey Single Dwelling Residential Area",
    71: "Two-Storey Medium Density Residential Area",
    72: "Residential - Low Density Residential Zone",
    61: "Green Infrastructure Corridor",
}

def road_tier(highway):
    """0 local / 1 arterial / 2 major, from an OSM highway value ('a;b' allowed)."""
    parts = str(highway).split(";")
    if any(p in TIER2 for p in parts):
        return 2
    if any(p in TIER1 for p in parts):
        return 1
    return 0

def parse_height(h, levels):
    """-> (height m, source) — source 1 OSM height tag, 2 OSM levels tag, 0 default.
    Trust every real tag; floor at 1 m so zero-height plates can't z-fight."""
    if h is not None and str(h) != "nan":
        try:
            v = float(str(h).split(";")[0])
            if math.isfinite(v) and v > 0:
                return max(v, 1.0), 1
        except ValueError:
            pass
    if levels is not None and str(levels) != "nan":
        try:
            m = re.match(r"[-+0-9.]+", str(levels).split(";")[0])
            if m:
                v = float(m.group()) * 3.2
                if math.isfinite(v) and v > 0:
                    return max(v, 1.0), 2
        except ValueError:
            pass
    return 4.0, 0  # single-storey baseline for untagged buildings

def quantize_ring(coords, ox, oy, closed):
    q = []
    for x, y in coords:
        qx = int(round((x - ox) * SCALE))
        qy = int(round((y - oy) * SCALE))
        if not q or (qx, qy) != q[-1]:
            q.append((qx, qy))
    if closed and len(q) > 1 and q[0] == q[-1]:
        q.pop()
    return q

def subdivide(q):
    out = [q[0]]
    for p in q[1:]:
        stack = [p]
        while stack:
            nxt = stack[-1]
            dx, dy = nxt[0] - out[-1][0], nxt[1] - out[-1][1]
            if I16MIN <= dx <= I16MAX and I16MIN <= dy <= I16MAX:
                out.append(stack.pop())
            else:
                stack.append(((out[-1][0] + nxt[0]) // 2, (out[-1][1] + nxt[1]) // 2))
    return out

class Packer:
    def __init__(self):
        self.lens, self.roles, self.starts, self.deltas = [], [], [], []

    def add(self, q, role=0):
        q = subdivide(q)
        if len(q) > 65535:
            q = q[:65535]
        self.lens.append(len(q))
        self.roles.append(role)
        self.starts.extend(q[0])
        for i in range(1, len(q)):
            self.deltas.extend((q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]))
        return q  # final (post-subdivision) vertices, for elevation sampling

class Terrain:
    """GLO-30 clip resampled onto a regular north-up NZTM grid; bilinear sampling."""
    def __init__(self, dem_path, minx, miny, maxx, maxy, buf=400.0):
        self.x0 = minx - buf
        self.y1 = maxy + buf                      # top (north) edge
        nx = int(math.ceil((maxx + buf - self.x0) / DEM_RES)) + 1
        ny = int(math.ceil((self.y1 - (miny - buf)) / DEM_RES)) + 1
        self.nx, self.ny = nx, ny
        self.grid = np.zeros((ny, nx), np.float32)
        with rasterio.open(dem_path) as src:
            reproject(
                source=src.read(1), destination=self.grid,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=from_origin(self.x0, self.y1, DEM_RES, DEM_RES),
                dst_crs="EPSG:2193", resampling=Resampling.average)
        self.grid = np.maximum(self.grid, 0.0)    # clamp sea to 0
        assert np.isfinite(self.grid).all()

    def sample(self, xs, ys):
        """Bilinear elevation (m) at NZTM coords; clamped to grid edges."""
        cf = np.clip((np.asarray(xs) - self.x0) / DEM_RES, 0, self.nx - 1.001)
        rf = np.clip((self.y1 - np.asarray(ys)) / DEM_RES, 0, self.ny - 1.001)
        c0, r0 = cf.astype(int), rf.astype(int)
        fc, fr = cf - c0, rf - r0
        g = self.grid
        return ((g[r0, c0] * (1 - fc) + g[r0, c0 + 1] * fc) * (1 - fr) +
                (g[r0 + 1, c0] * (1 - fc) + g[r0 + 1, c0 + 1] * fc) * fr)

def main():
    print("reading geojson ...")
    bld = gpd.read_file(f"{DATA}/auckland_buildings.geojson").to_crs(2193)
    rds = gpd.read_file(f"{DATA}/auckland_roads_hwy.geojson").to_crs(2193)

    minx, miny, maxx, maxy = bld.total_bounds
    ox, oy = minx, miny
    print(f"origin (NZTM): {ox:.1f}, {oy:.1f}   extent: {maxx-minx:.0f} x {maxy-miny:.0f} m")

    print("resampling 2024 LiDAR DEM to NZTM grid ...")
    terr = Terrain(f"{DATA}/auckland_dem_2024.tif", minx, miny, maxx, maxy)
    print(f"terrain grid: {terr.nx} x {terr.ny} @ {DEM_RES:.0f} m, "
          f"elev {terr.grid.min():.1f}..{terr.grid.max():.1f} m")

    # ---- zoning: Unitary Plan class per building (centroid within zone) ----
    # official full-region Unitary Plan download (bbox-filtered read), falling
    # back to the FeatureServer extract fetched by fetch_zoning.py
    import os
    up_full = f"{DATA}/Unitary_Plan_Base_Zone_-2359022460831976222.geojson"
    zon_path = up_full if os.path.exists(up_full) else f"{DATA}/auckland_zoning.geojson"
    print(f"zoning source: {os.path.basename(zon_path)}")
    zon = gpd.read_file(zon_path, bbox=BBOX_4326).to_crs(2193)[["ZONE", "geometry"]]
    print(f"  {len(zon)} zone polygons in bbox")
    cent = gpd.GeoDataFrame(geometry=bld.geometry.centroid, crs=bld.crs)
    joined = gpd.sjoin(cent, zon, how="left", predicate="within")
    zfirst = joined.groupby(level=0)["ZONE"].first()
    zclass_all = np.zeros(len(bld), np.uint8)
    zcode_all = np.zeros(len(bld), np.uint8)   # raw Unitary Plan ZONE code (0 = none)
    for i, code in zfirst.items():
        if code == code:  # skip NaN (no zone match)
            zclass_all[i] = ZONE_CLASS.get(int(code), 0)
            zcode_all[i] = int(code)

    # ---- buildings ----
    bp = Packer()
    rings_per_bld, heights, h_src, b_zone, b_zcode, cxs, cys = [], [], [], [], [], [], []
    kept_geoms = []                 # footprints in kept order, for DSM sampling
    names = []                      # sparse [keptIndex, OSM name] pairs
    name_col = bld.get("name")
    skipped = 0
    for bi, (geom, h, lv, nm) in enumerate(
            zip(bld.geometry, bld.get("height"), bld.get("building:levels"), name_col)):
        polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        nrings = 0
        for poly in polys:
            poly = orient(poly, 1.0)
            ext = quantize_ring(poly.exterior.coords, ox, oy, True)
            if len(ext) < 3:
                skipped += 1
                continue
            bp.add(ext, 0)
            nrings += 1
            for hole in poly.interiors:
                hq = quantize_ring(hole.coords, ox, oy, True)
                if len(hq) < 3:
                    continue
                bp.add(hq, 1)
                nrings += 1
        if nrings == 0:
            continue
        rings_per_bld.append(min(nrings, 255))
        hv, hs = parse_height(h, lv)
        heights.append(hv)
        h_src.append(hs)
        b_zone.append(zclass_all[bi])
        b_zcode.append(zcode_all[bi])
        if nm is not None and str(nm) not in ("nan", ""):
            names.append([len(rings_per_bld) - 1, str(nm)[:80]])
        kept_geoms.append(geom)
        c = geom.centroid
        cxs.append(c.x)
        cys.append(c.y)
    n_bld = len(rings_per_bld)
    bases = terr.sample(np.array(cxs), np.array(cys)).astype(np.float32)

    # ---- LiDAR-derived heights for untagged buildings ----
    # 2024 DSM (top of surface, 2 m) minus ground at the centroid: the median
    # DSM sample inside each footprint (interior pixels only) is the roof, so
    # height = roof median − base. OSM-tagged heights are kept untouched.
    import pandas as pd
    with rasterio.open(f"{DATA}/auckland_dsm_2024.tif") as src:
        dsm = src.read(1)
        labels = rasterize(
            ((g, i + 1) for i, g in enumerate(kept_geoms)),
            out_shape=dsm.shape, transform=src.transform,
            fill=0, all_touched=False, dtype="uint32")
    lm = labels.ravel() > 0
    tops = (pd.DataFrame({"lbl": labels.ravel()[lm], "top": dsm.ravel()[lm]})
            .groupby("lbl")["top"].median())
    h_arr = np.array(heights, np.float32)
    s_arr = np.array(h_src, np.uint8)
    idx = tops.index.to_numpy().astype(int) - 1
    hli = tops.to_numpy(np.float32) - bases[idx]
    ok = (s_arr[idx] == 0) & np.isfinite(hli) & (hli >= 2.0) & (hli <= 350.0)
    h_arr[idx[ok]] = hli[ok]
    s_arr[idx[ok]] = 3
    heights, h_src = h_arr, s_arr
    n_def = int((s_arr == 0).sum())
    print(f"LiDAR DSM heights: {int(ok.sum())} buildings snapped "
          f"(median {np.median(h_arr[s_arr == 3]):.1f} m, "
          f"p95 {np.percentile(h_arr[s_arr == 3], 95):.1f} m); "
          f"{n_def} remain at 4 m default")
    print(f"buildings: {n_bld} kept, {skipped} degenerate rings skipped, {len(bp.lens)} rings")
    print(f"building base elevations: {bases.min():.1f}..{bases.max():.1f} m "
          f"(mean {bases.mean():.1f})")
    zc = np.bincount(np.array(b_zone, np.uint8), minlength=7)
    print(f"zoning classes: other {zc[0]}, res {zc[1]}, biz {zc[2]}, ind {zc[3]}, "
          f"open {zc[4]}, special {zc[5]}, coastal {zc[6]}")
    hs = np.bincount(np.array(h_src, np.uint8), minlength=4)
    print(f"height source: {hs[1]} OSM height, {hs[2]} OSM levels, {hs[3]} LiDAR DSM, "
          f"{hs[0]} default; {len(names)} named buildings")
    zone_names_meta = {str(c): ZONE_NAMES.get(c, f"zone {c}")
                       for c in sorted(set(b_zcode)) if c}

    # ---- evidence for the corridor-intensification story ----
    # distance from each building to the nearest major/arterial road, then the
    # share of residential buildings in the higher-density zones (THAB 8,
    # Mixed Housing Urban 60, Two-Storey Medium Density 71) near vs far
    majors = rds.loc[[road_tier(h) >= 1 for h in rds["highway"]], ["geometry"]]
    cent_kept = gpd.GeoDataFrame(
        {"i": range(n_bld)}, geometry=gpd.points_from_xy(cxs, cys), crs=2193)
    dmaj = (gpd.sjoin_nearest(cent_kept, majors, distance_col="d")
            .groupby("i")["d"].min().reindex(range(n_bld)).to_numpy())
    is_res = np.array(b_zone) == 1
    is_dense = np.isin(np.array(b_zcode), (8, 60, 71))
    near_m, far_m = is_res & (dmaj <= 150), is_res & (dmaj >= 300)
    corridor = {
        "nearDist": 150, "farDist": 300,
        "nearPct": int(round(100 * is_dense[near_m].mean())),
        "farPct": int(round(100 * is_dense[far_m].mean())),
        "nNear": int(near_m.sum()), "nFar": int(far_m.sum()),
    }
    print(f"corridor evidence: {corridor['nearPct']}% of {corridor['nNear']} residential "
          f"buildings <=150 m of an arterial are in density zones, vs "
          f"{corridor['farPct']}% of {corridor['nFar']} beyond 300 m")

    # ---- roads (per-vertex elevation + hierarchy tier) ----
    rp = Packer()
    r_elev, r_tier = [], []
    for geom, hwy in zip(rds.geometry, rds["highway"]):
        tier = road_tier(hwy)
        lines = list(geom.geoms) if geom.geom_type == "MultiLineString" else [geom]
        for line in lines:
            q = quantize_ring(line.coords, ox, oy, False)
            if len(q) < 2:
                continue
            q = rp.add(q)
            r_tier.append(tier)
            xs = np.array([ox + p[0] / SCALE for p in q])
            ys = np.array([oy + p[1] / SCALE for p in q])
            r_elev.extend(np.round(terr.sample(xs, ys) * SCALE).astype(int))
    n_road = len(rp.lens)
    r_elev = np.array(r_elev, np.int16)
    r_tier = np.array(r_tier, np.uint8)
    counts = np.bincount(r_tier, minlength=3)
    print(f"roads: {n_road} polylines ({counts[2]} major, {counts[1]} arterial, "
          f"{counts[0]} local), {len(r_elev)} elevated vertices")

    # ---- polyline packer for infrastructure layers (same scheme as roads) ----
    def pack_polylines(gdf):
        pk, elev = Packer(), []
        for geom in gdf.geometry:
            lines = list(geom.geoms) if geom.geom_type == "MultiLineString" else [geom]
            for line in lines:
                q = quantize_ring(line.coords, ox, oy, False)
                if len(q) < 2:
                    continue
                q = pk.add(q)
                xs = np.array([ox + p[0] / SCALE for p in q])
                ys = np.array([oy + p[1] / SCALE for p in q])
                elev.extend(np.round(terr.sample(xs, ys) * SCALE).astype(int))
        return pk, np.array(elev, np.int16)

    # ---- power grid (OSM): overhead lines + substations/transformers ----
    pwr_lines = gpd.read_file(f"{DATA}/auckland_power_lines.geojson").to_crs(2193)
    pw, pw_elev = pack_polylines(pwr_lines)
    pwr_pts = gpd.read_file(f"{DATA}/auckland_power_points.geojson").to_crs(2193)
    ppx = pwr_pts.geometry.x.to_numpy()
    ppy = pwr_pts.geometry.y.to_numpy()
    pw_pt_xy = np.empty(len(ppx) * 2, np.int32)
    pw_pt_xy[0::2] = np.round((ppx - ox) * SCALE).astype(np.int32)
    pw_pt_xy[1::2] = np.round((ppy - oy) * SCALE).astype(np.int32)
    pw_pt_e = np.round(terr.sample(ppx, ppy) * SCALE).astype(np.int16)
    pw_pt_t = (pwr_pts["power"] == "substation").to_numpy().astype(np.uint8)
    print(f"power: {len(pw.lens)} lines, {len(pw_pt_e)} points "
          f"({int(pw_pt_t.sum())} substations)")

    # ---- water (OSM): streams, drains, pipelines ----
    wat = gpd.read_file(f"{DATA}/auckland_water_osm.geojson").to_crs(2193)
    wa, wa_elev = pack_polylines(wat)
    print(f"water: {len(wa.lens)} lines")

    # ---- transit layers (OSM): rail, ferry routes, cycleways ----
    # bbox-filtered read + hard clip (official regional files carry full-length
    # routes; without the clip, lines would run far off the terrain)
    from shapely.geometry import box as shp_box
    clip_geom = shp_box(*BBOX_4326)
    def read_clip(path, **kw):
        g = gpd.read_file(path, bbox=BBOX_4326, **kw)
        return gpd.clip(g, clip_geom).to_crs(2193)

    # polyline packer that also records, per packed line, an index into an
    # attribute table — so routes stay hoverable in the viewer
    def pack_polylines_attr(gdf, cols):
        pk, elev, line_attr, attrs = Packer(), [], [], []
        for _, row in gdf.iterrows():
            geom = row.geometry
            if geom.geom_type == "LineString":
                geoms = [geom]
            elif geom.geom_type == "MultiLineString":
                geoms = list(geom.geoms)
            else:
                continue
            ai = len(attrs)
            attrs.append([("" if row.get(c) is None or str(row.get(c)) == "nan"
                           else str(row.get(c)).strip()) for c in cols])
            used = False
            for line in geoms:
                q = quantize_ring(line.coords, ox, oy, False)
                if len(q) < 2:
                    continue
                q = pk.add(q)
                line_attr.append(ai)
                used = True
                xs = np.array([ox + p[0] / SCALE for p in q])
                ys = np.array([oy + p[1] / SCALE for p in q])
                elev.extend(np.round(terr.sample(xs, ys) * SCALE).astype(int))
            if not used:
                attrs.pop()
        return (pk, np.array(elev, np.int16),
                np.array(line_attr, np.uint16), attrs)

    # rail: official AT Train_Route service patterns, deduped to one line per
    # route number so overlapping patterns don't overdraw the corridor
    tr_all = read_clip(f"{DATA}/Train_Route.geojson")
    rl_gdf = tr_all.sort_values("OBJECTID").drop_duplicates("ROUTENUMBER")
    print(f"train routes: {len(tr_all)} AT patterns -> {len(rl_gdf)} unique lines "
          f"({', '.join(sorted(rl_gdf['ROUTENUMBER'].astype(str)))})")
    rl, rl_elev, rl_attr, rl_routes = pack_polylines_attr(
        rl_gdf, ["ROUTENUMBER", "ROUTENAME"])
    # ferry ways from OSM run to Waiheke and beyond — clip like the AT files
    fe, fe_elev = pack_polylines(read_clip(f"{DATA}/auckland_ferry_routes.geojson"))
    # cycleways: official AT Cycling_Network (facility type, road, local board
    # kept for hover), replacing the OSM highway=cycleway extract
    cy_gdf = read_clip(f"{DATA}/Cycling_Network.geojson")
    cy, cy_elev, cy_attr, cy_info = pack_polylines_attr(
        cy_gdf, ["ROADNAME", "TYPEOFFACILITY", "STATUS", "LOCALBOARD"])
    print(f"cycleways: {len(cy_gdf)} AT facilities in bbox "
          f"({cy_gdf['TYPEOFFACILITY'].nunique()} facility types)")
    print(f"transit: {len(rl.lens)} rail, {len(fe.lens)} ferry-route, "
          f"{len(cy.lens)} cycleway lines")

    # ---- recent transit: CRL tunnels + bus-route network (with multiplicity) ----
    cr, cr_elev = pack_polylines(gpd.read_file(f"{DATA}/auckland_crl.geojson").to_crs(2193))
    # bus: official AT BusService route patterns (multiplicity kept — corridors
    # served by many patterns stack additively in the viewer)
    bu_gdf = read_clip(f"{DATA}/BusService_busroutes.geojson")
    print(f"bus: {len(bu_gdf)} AT route patterns "
          f"({bu_gdf['ROUTENUMBER'].nunique()} route numbers)")
    bu, bu_elev, bu_attr, bu_routes = pack_polylines_attr(
        bu_gdf, ["ROUTENUMBER", "ROUTENAME"])

    # school bus routes: separate AT dataset (MODE="School Bus"), own layer
    sb_gdf = read_clip(f"{DATA}/BusService_schoolbusroutes.geojson")
    print(f"school bus: {len(sb_gdf)} AT school patterns in bbox "
          f"(of 489 regional)")
    sb, sb_elev, sb_attr, sb_routes = pack_polylines_attr(
        sb_gdf, ["ROUTENUMBER", "ROUTENAME"])

    # AT stop points (bus + school bus): quantized positions + names for hover
    def pack_stops(path):
        g = read_clip(path)
        xs, ys = g.geometry.x.to_numpy(), g.geometry.y.to_numpy()
        xy = np.empty(len(xs) * 2, np.int32)
        xy[0::2] = np.round((xs - ox) * SCALE).astype(np.int32)
        xy[1::2] = np.round((ys - oy) * SCALE).astype(np.int32)
        e = np.round(terr.sample(xs, ys) * SCALE).astype(np.int16)
        names = [(str(r.get("STOPNAME") or "Stop") + " · stop " +
                  str(r.get("STOPCODE") or "?")) for _, r in g.iterrows()]
        return xy, e, names
    bs_xy, bs_e, bs_names = pack_stops(f"{DATA}/BusService_-busstops.geojson")
    sbs_xy, sbs_e, sbs_names = pack_stops(f"{DATA}/BusService_schoolbusstops.geojson")
    print(f"stops: {len(bs_names)} bus, {len(sbs_names)} school bus in bbox")


    # wastewater: Watercare pipe network, laterals dropped to keep the mains
    ww_gdf = read_clip(f"{DATA}/Wastewater_Pipe.geojson")
    if "FAC_DESC" in ww_gdf.columns:
        before = len(ww_gdf)
        ww_gdf = ww_gdf[~ww_gdf["FAC_DESC"].astype(str)
                        .str.contains("lateral", case=False, na=False)]
        print(f"wastewater: {before} pipes in bbox -> {len(ww_gdf)} after "
              f"dropping laterals; top types: "
              f"{ww_gdf['FAC_DESC'].value_counts().head(4).to_dict()}")
    ww, ww_elev = pack_polylines(ww_gdf)
    tr2 = Transformer.from_crs(4326, 2193, always_xy=True)
    crl_st = []
    for lon, lat, nm in [(174.7677, -36.8442, "Waitematā"),
                         (174.7623, -36.8503, "Te Waihorotiu"),
                         (174.7585, -36.8577, "Karanga-a-Hape"),
                         (174.7594, -36.8687, "Maungawhau")]:
        sx, sy = tr2.transform(lon, lat)
        e = float(terr.sample(np.array([sx]), np.array([sy]))[0])
        crl_st.append([int(round((sx - ox) * SCALE)), int(round((sy - oy) * SCALE)),
                       int(round(e * SCALE)), nm])
    print(f"recent transit: {len(cr.lens)} CRL ways, {len(bu.lens)} bus segments, "
          f"{len(crl_st)} CRL stations")

    # rail stations: AT Train_Station platform stops collapsed to stations
    # (strip trailing "Train Station N"), merged with the CRL four — CRL
    # naming (with macrons) wins inside 150 m
    st_gdf = read_clip(f"{DATA}/Train_Station.geojson")
    st_gdf["clean"] = (st_gdf["STOPNAME"].astype(str)
                       .str.replace(r"\s*Train Station\s*\d*$", "", regex=True))
    stations = [list(s) for s in crl_st]
    for nm, grp in st_gdf.groupby("clean"):
        sx, sy = float(grp.geometry.x.mean()), float(grp.geometry.y.mean())
        qx = int(round((sx - ox) * SCALE))
        qy = int(round((sy - oy) * SCALE))
        if any((qx - s[0]) ** 2 + (qy - s[1]) ** 2 < (150 * SCALE) ** 2
               for s in stations):
            continue
        e = float(terr.sample(np.array([sx]), np.array([sy]))[0])
        stations.append([qx, qy, int(round(e * SCALE)), str(nm)])
    print(f"stations: {len(stations)} ({len(crl_st)} CRL + "
          f"{len(stations) - len(crl_st)} AT network)")

    t_elev = np.round(terr.grid * SCALE).astype(np.int16)

    # ---- terrain cell mask: 0 land, 1 sea, 2 park ----
    # parks: official Auckland Council Park Extents (3,944 regional records),
    # rasterized onto the SAME grid so parkland drapes the relief, and ALSO
    # packed as polygons with attributes so parks are hoverable in the viewer
    parks = read_clip(f"{DATA}/Park_Extents_-2540698116271247425.geojson")
    parks = parks[parks.geometry.type.isin(["Polygon", "MultiPolygon"])]
    park_grid = rasterize(
        parks.geometry, out_shape=terr.grid.shape,
        transform=from_origin(terr.x0, terr.y1, DEM_RES, DEM_RES),
        fill=0, default_value=1, all_touched=True).astype(bool)
    t_mask = np.zeros(terr.grid.shape, np.uint8)
    t_mask[park_grid] = 2
    t_mask[t_elev == 0] = 1          # sea wins over park at the water's edge
    print(f"terrain mask: {(t_mask == 1).sum()} sea, {(t_mask == 2).sum()} park, "
          f"{(t_mask == 0).sum()} land cells")

    pk = Packer()
    park_rings, park_info = [], []

    def clean(v):
        s = "" if v is None else str(v).strip()
        return "" if s.lower() in ("nan", "none") else s

    for _, row in parks.iterrows():
        geom = row.geometry
        polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        nr = 0
        for poly in polys:
            poly = orient(poly, 1.0)
            ext = quantize_ring(poly.exterior.coords, ox, oy, True)
            if len(ext) < 3:
                continue
            pk.add(ext, 0)
            nr += 1
            for hole in poly.interiors:
                hq = quantize_ring(hole.coords, ox, oy, True)
                if len(hq) >= 3:
                    pk.add(hq, 1)
                    nr += 1
        if nr == 0:
            continue
        park_rings.append(min(nr, 255))
        # [name, site id, local board, street address, city] — SITEDESCRIPTION
        # dropped as redundant with DESCRIPTION
        park_info.append([
            clean(row.get("DESCRIPTION"))[:80], clean(row.get("SITE")),
            clean(row.get("LOCALBOARD")),
            (clean(row.get("STREETNUMBER")) + " " + clean(row.get("STREETNAME"))).strip()[:60],
            clean(row.get("CITY"))])
    print(f"parks: {len(park_rings)} hoverable in study area "
          f"(of {3944} regional), {len(pk.lens)} rings")

    # ---- tsunami evacuation zones (Auckland Emergency Management, CC-BY) ----
    # rasterized per severity onto the same grid: 0 none, 1 yellow, 2 orange, 3 red
    tsu_path = f"{DATA}/Tsunami_Evacuation_Zone_7560488303546174784.geojson"
    t_tsu = np.zeros(terr.grid.shape, np.uint8)
    if os.path.exists(tsu_path):
        tsu = gpd.read_file(tsu_path, bbox=BBOX_4326).to_crs(2193)
        sev = {"Yellow": 1, "Orange": 2, "Red": 3}
        for zt, val in sev.items():
            geoms = tsu.loc[tsu["ZONETYPE"] == zt, "geometry"]
            if geoms.empty:
                continue
            g = rasterize(geoms, out_shape=terr.grid.shape,
                          transform=from_origin(terr.x0, terr.y1, DEM_RES, DEM_RES),
                          fill=0, default_value=val, all_touched=True)
            t_tsu = np.maximum(t_tsu, g.astype(np.uint8))
        print(f"tsunami zones: {(t_tsu == 3).sum()} red, {(t_tsu == 2).sum()} orange, "
              f"{(t_tsu == 1).sum()} yellow cells")
    else:
        print("tsunami zones: source file missing, layer empty")

    # ---- individual trees: position + sampled ground elevation ----
    trees = gpd.read_file(f"{DATA}/auckland_trees.geojson").to_crs(2193)
    txs = trees.geometry.x.to_numpy()
    tys = trees.geometry.y.to_numpy()
    tree_xy = np.empty(len(txs) * 2, np.int32)
    tree_xy[0::2] = np.round((txs - ox) * SCALE).astype(np.int32)
    tree_xy[1::2] = np.round((tys - oy) * SCALE).astype(np.int32)
    tree_e = np.round(terr.sample(txs, tys) * SCALE).astype(np.int16)
    print(f"trees: {len(tree_e)} points, elev {tree_e.min()/10:.0f}..{tree_e.max()/10:.0f} m")

    # ---- population: Stats NZ 250 m estimated-resident-population grid ----
    # SA1 ERP spread over dwelling locations and summed per NZTM-aligned cell;
    # Stats NZ label it a customised dataset, NOT official statistics. Layer is
    # optional — packed only when a datafinder export (or fetch_population.py
    # output) is present under datasets/.
    POP_ENABLED = False   # staged for a later release — flip to True to pack
    pop_dir = (f"{DATA}/statsnz-new-zealand-estimated-resident-population-"
               f"grid-250-metre-SHP")
    pop_path = next((p for p in (
        f"{DATA}/population_grid_250m.geojson",
        f"{pop_dir}/new-zealand-estimated-resident-population-grid-250-metre.shp",
    ) if os.path.exists(p)), None) if POP_ENABLED else None
    t_pop = pop_meta = None
    if pop_path:
        from shapely.geometry import box as shp_box
        pg = gpd.read_file(pop_path).to_crs(2193)
        sel = pg[pg.intersects(shp_box(minx, miny, maxx, maxy))]
        # coastal cells are clipped to the shoreline, so their bounds are NOT
        # lattice-aligned — index by the dataset's original cell centroids
        # (CENTROID_X/Y fields), which always sit at lattice centre +125 m
        cxs = (sel["CENTROID_X"] if "CENTROID_X" in sel
               else sel.geometry.centroid.x).to_numpy(float)
        cys = (sel["CENTROID_Y"] if "CENTROID_Y" in sel
               else sel.geometry.centroid.y).to_numpy(float)
        gx0 = math.floor(cxs.min() / 250) * 250
        gy1 = math.ceil(cys.max() / 250) * 250
        pnx = int(math.floor((cxs.max() - gx0) / 250)) + 1
        pny = int(math.floor((gy1 - cys.min()) / 250)) + 1
        t_pop = np.zeros((pny, pnx), np.uint16)
        t_pop22 = np.zeros((pny, pnx), np.uint16)
        pc = np.floor((cxs - gx0) / 250).astype(int)
        pr = np.floor((gy1 - cys) / 250).astype(int)
        # ERP values are fractional after the dwelling spread — round to people
        t_pop[pr, pc] = np.round(sel["PopEst2025"].to_numpy(float)).astype(np.uint16)
        t_pop22[pr, pc] = np.round(sel["PopEst2022"].to_numpy(float)).astype(np.uint16)
        pop_meta = {"x0": int(round((gx0 - ox) * SCALE)),
                    "y1": int(round((gy1 - oy) * SCALE)),
                    "nx": pnx, "ny": pny, "step": int(250 * SCALE),
                    "max": int(t_pop.max()), "tot": int(t_pop.sum()),
                    "tot22": int(t_pop22.sum())}
        print(f"population: {len(sel)} cells, 2025 total {t_pop.sum():,} "
              f"(2022 {t_pop22.sum():,}), max cell {t_pop.max():,}")
    else:
        print("population: Stats NZ grid not found, layer omitted")

    # Devonport wharf -> downtown ferry terminal, quantized like everything else
    tr = Transformer.from_crs(4326, 2193, always_xy=True)
    ferry = []
    for lon, lat in [(174.7952, -36.8330), (174.7670, -36.8420)]:
        fx, fy = tr.transform(lon, lat)
        ferry.append([int(round((fx - ox) * SCALE)), int(round((fy - oy) * SCALE))])

    payload = {
        "meta": {
            "scale": SCALE, "nBld": n_bld, "nRoad": n_road,
            # terrain grid placement, decimeters relative to (ox, oy); row 0 = north
            "tNx": terr.nx, "tNy": terr.ny,
            "tX0": int(round((terr.x0 - ox) * SCALE)),
            "tY1": int(round((terr.y1 - oy) * SCALE)),
            "tStep": int(DEM_RES * SCALE),
            "ferry": ferry,
            "names": names,                 # sparse [buildingIndex, OSM name]
            "zoneNames": zone_names_meta,   # Unitary Plan ZONE code -> official name
            "corridorStats": corridor,      # density-near-arterials evidence
            "crlStations": crl_st,          # [qx, qy, elev_dm, name]
            "stations": stations,           # all rail stations incl. CRL
            "parkInfo": park_info,          # [name, site, local board, address, city]
            "busRoutes": bu_routes,         # [ROUTENUMBER, ROUTENAME] per pattern
            "schoolRoutes": sb_routes,
            "trainRoutes": rl_routes,
            "cycleInfo": cy_info,           # [road, facility type, status, local board]
            "busStops": bs_names,           # "name · stop code", aligned with bsXY
            "schoolStops": sbs_names,
        },
        "bLens": b64(np.array(bp.lens, np.uint16)),
        "bRoles": b64(np.array(bp.roles, np.uint8)),
        "bStarts": b64(np.array(bp.starts, np.int32)),
        "bDeltas": b64(np.array(bp.deltas, np.int16)),
        "bRings": b64(np.array(rings_per_bld, np.uint8)),
        "bHeights": b64(np.array(heights, np.float32)),
        "bBase": b64(bases),
        "bZone": b64(np.array(b_zone, np.uint8)),
        "bZoneCode": b64(np.array(b_zcode, np.uint8)),
        "bHSrc": b64(np.array(h_src, np.uint8)),
        "rLens": b64(np.array(rp.lens, np.uint16)),
        "rStarts": b64(np.array(rp.starts, np.int32)),
        "rDeltas": b64(np.array(rp.deltas, np.int16)),
        "rElev": b64(r_elev),
        "rTier": b64(r_tier),
        "tElev": b64(t_elev),
        "tMask": b64(t_mask),
        "tTsu": b64(t_tsu),
        "vTreeXY": b64(tree_xy),
        "vTreeE": b64(tree_e),
        "pwLens": b64(np.array(pw.lens, np.uint16)),
        "pwStarts": b64(np.array(pw.starts, np.int32)),
        "pwDeltas": b64(np.array(pw.deltas, np.int16)),
        "pwElev": b64(pw_elev),
        "pwPtXY": b64(pw_pt_xy),
        "pwPtE": b64(pw_pt_e),
        "pwPtT": b64(pw_pt_t),
        "waLens": b64(np.array(wa.lens, np.uint16)),
        "waStarts": b64(np.array(wa.starts, np.int32)),
        "waDeltas": b64(np.array(wa.deltas, np.int16)),
        "waElev": b64(wa_elev),
        "rlLens": b64(np.array(rl.lens, np.uint16)),
        "rlStarts": b64(np.array(rl.starts, np.int32)),
        "rlDeltas": b64(np.array(rl.deltas, np.int16)),
        "rlElev": b64(rl_elev),
        "feLens": b64(np.array(fe.lens, np.uint16)),
        "feStarts": b64(np.array(fe.starts, np.int32)),
        "feDeltas": b64(np.array(fe.deltas, np.int16)),
        "feElev": b64(fe_elev),
        "cyLens": b64(np.array(cy.lens, np.uint16)),
        "cyStarts": b64(np.array(cy.starts, np.int32)),
        "cyDeltas": b64(np.array(cy.deltas, np.int16)),
        "cyElev": b64(cy_elev),
        "crLens": b64(np.array(cr.lens, np.uint16)),
        "crStarts": b64(np.array(cr.starts, np.int32)),
        "crDeltas": b64(np.array(cr.deltas, np.int16)),
        "crElev": b64(cr_elev),
        "buLens": b64(np.array(bu.lens, np.uint16)),
        "buStarts": b64(np.array(bu.starts, np.int32)),
        "buDeltas": b64(np.array(bu.deltas, np.int16)),
        "buElev": b64(bu_elev),
        "wwLens": b64(np.array(ww.lens, np.uint16)),
        "wwStarts": b64(np.array(ww.starts, np.int32)),
        "wwDeltas": b64(np.array(ww.deltas, np.int16)),
        "wwElev": b64(ww_elev),
        "sbLens": b64(np.array(sb.lens, np.uint16)),
        "sbStarts": b64(np.array(sb.starts, np.int32)),
        "sbDeltas": b64(np.array(sb.deltas, np.int16)),
        "sbElev": b64(sb_elev),
        "buAttr": b64(bu_attr),
        "sbAttr": b64(sb_attr),
        "rlAttr": b64(rl_attr),
        "cyAttr": b64(cy_attr),
        "bsXY": b64(bs_xy), "bsE": b64(bs_e),
        "sbsXY": b64(sbs_xy), "sbsE": b64(sbs_e),
        "pkLens": b64(np.array(pk.lens, np.uint16)),
        "pkRoles": b64(np.array(pk.roles, np.uint8)),
        "pkStarts": b64(np.array(pk.starts, np.int32)),
        "pkDeltas": b64(np.array(pk.deltas, np.int16)),
        "pkRings": b64(np.array(park_rings, np.uint8)),
    }
    if t_pop is not None:
        payload["tPop"] = b64(t_pop)
        payload["tPop22"] = b64(t_pop22)
        payload["meta"]["pop"] = pop_meta

    assert sum(bp.lens) - len(bp.lens) == len(bp.deltas) // 2
    assert sum(rp.lens) - len(rp.lens) == len(rp.deltas) // 2
    assert len(bp.roles) == len(bp.lens) and sum(rings_per_bld) == len(bp.lens)
    assert len(bases) == n_bld and np.isfinite(bases).all()
    assert len(r_elev) == sum(rp.lens)
    assert len(r_tier) == n_road
    assert t_elev.shape == (terr.ny, terr.nx)
    assert t_mask.shape == t_elev.shape == t_tsu.shape
    assert len(tree_e) == len(tree_xy) // 2
    assert len(b_zone) == n_bld == len(b_zcode) == len(h_src)
    assert all(0 <= i < n_bld for i, _ in names)
    assert sum(park_rings) == len(pk.lens) == len(pk.roles)
    assert len(park_info) == len(park_rings)
    assert len(bu_attr) == len(bu.lens) and int(bu_attr.max()) < len(bu_routes)
    assert len(sb_attr) == len(sb.lens) and int(sb_attr.max()) < len(sb_routes)
    assert len(rl_attr) == len(rl.lens) and int(rl_attr.max()) < len(rl_routes)
    assert len(cy_attr) == len(cy.lens) and int(cy_attr.max()) < len(cy_info)
    assert len(bs_names) == len(bs_xy) // 2 == len(bs_e)
    assert len(sbs_names) == len(sbs_xy) // 2 == len(sbs_e)
    assert all(len(s) == 4 for s in stations)
    assert sum(pw.lens) - len(pw.lens) == len(pw.deltas) // 2 and len(pw_elev) == sum(pw.lens)
    assert sum(wa.lens) - len(wa.lens) == len(wa.deltas) // 2 and len(wa_elev) == sum(wa.lens)
    assert len(pw_pt_e) == len(pw_pt_xy) // 2 == len(pw_pt_t)

    # ---- assemble html ----
    libs = []
    for path in [
        "build/three.min.js",
        "examples/js/controls/OrbitControls.js",
        "examples/js/postprocessing/Pass.js",
        "examples/js/postprocessing/EffectComposer.js",
        "examples/js/postprocessing/RenderPass.js",
        "examples/js/postprocessing/ShaderPass.js",
        "examples/js/shaders/CopyShader.js",
        "examples/js/shaders/LuminosityHighPassShader.js",
        "examples/js/postprocessing/UnrealBloomPass.js",
    ]:
        with open(f"{VENDOR}/{path}") as f:
            libs.append(f"<script>\n{f.read()}\n</script>")
    with open(f"{VENDOR}/src/earcut.js") as f:
        ec = f.read()
    ec = ec.replace("module.exports = earcut;", "window.earcut = earcut;")
    ec = ec.replace("module.exports.default = earcut;", "")
    libs.append(f"<script>\n{ec}\n</script>")

    with open(f"{ROOT}/build/template_dem.html") as f:
        html = f.read()
    html = html.replace("<!--LIBS-->", "\n".join(libs))
    html = html.replace("/*PAYLOAD*/", f"const P = {json.dumps(payload)};")

    out = f"{ROOT}/auckland-scifi-terrain.html"
    with open(out, "w") as f:
        f.write(html)
    print(f"wrote {out}  ({len(html)/1e6:.2f} MB)")

if __name__ == "__main__":
    sys.exit(main())
