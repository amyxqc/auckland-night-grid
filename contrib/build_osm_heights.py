#!/usr/bin/env python
"""Derive OSM-contributable building heights from Auckland Council's 2024
LiDAR DSM/DEM tile services.

For every OSM building *way* with no usable `height` tag, computes
    height = roof level - ground level
where roof level is aggregated from DSM samples strictly inside the footprint
(median AND p90 — OSM defines `height` as ground to the topmost point, so p90
is the value to contribute; the median is reported for QA), and ground is the
bare-earth DEM at the footprint centroid.

Output CSV columns:
    element, osmid, lon, lat, height_p90_m, height_median_m, ground_m,
    n_samples, iqr_m, dsm_res_m
Rows are appended per chunk, so a long regional run yields usable results
progressively. Confidence guidance: prefer rows with n_samples >= 8 and
iqr_m <= 2 (flat clean roofs); pitched roofs show larger IQR by nature.

License: derived from Auckland Council LiDAR 2024 (CC-BY 4.0) and OSM way
geometry (ODbL). Direct OSM import additionally requires a CC-BY -> ODbL
waiver from Auckland Council plus the OSM import process — see
contrib/README.md.

Usage:
    python3 contrib/build_osm_heights.py                 # city-centre study area
    python3 contrib/build_osm_heights.py W S E N [out]   # any bbox (deg, EPSG:4326)
"""
import csv
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import lerc
import numpy as np
import osmnx as ox
import pandas as pd
import requests
from rasterio.features import rasterize
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "contrib" / "tile_cache"
SVC = ("https://tiledimageservices1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/"
       "services/{name}/ImageServer")
TILE_ORIGIN = (-4020763.26772284, 19997963.9429363)
TSIZE = 256
DSM_LOD, DSM_RES = 7, 4.0        # 4 m: good medians/p90 at regional scale
DEM_LOD, DEM_RES = 6, 8.0
CHUNK_DEG = 0.05                 # ~4.5 x 5.5 km processing chunks
DEFAULT_BBOX = (174.72, -36.90, 174.82, -36.82)

ox.settings.log_console = False
ox.settings.requests_timeout = 300
ox.settings.cache_folder = str(ROOT / "cache")

session = requests.Session()


def fetch_tile(name, lod, r, c):
    """One LERC tile, disk-cached; returns bytes or None."""
    p = CACHE / name / str(lod) / f"{r}_{c}.lerc"
    if p.exists():
        return p.read_bytes() or None
    p.parent.mkdir(parents=True, exist_ok=True)
    resp = session.get(SVC.format(name=name) + f"/tile/{lod}/{r}/{c}", timeout=120)
    blob = resp.content if resp.status_code == 200 else b""
    p.write_bytes(blob)
    return blob or None


def mosaic(name, lod, res, x0, y0, x1, y1):
    """LERC tile mosaic covering an NZTM box -> (array, rasterio transform)."""
    ox0, oy0 = TILE_ORIGIN
    span = res * TSIZE
    c0, c1 = int((x0 - ox0) // span), int((x1 - ox0) // span)
    r0, r1 = int((oy0 - y1) // span), int((oy0 - y0) // span)
    grid = np.zeros(((r1 - r0 + 1) * TSIZE, (c1 - c0 + 1) * TSIZE), np.float32)
    jobs = [(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        blobs = list(pool.map(lambda rc: fetch_tile(name, lod, *rc), jobs))
    for (r, c), blob in zip(jobs, blobs):
        if not blob:
            continue
        code, data, mask = lerc.decode(blob)
        if code != 0:
            continue
        if mask is not None:
            data = np.where(mask, data, 0.0)
        grid[(r - r0) * TSIZE:(r - r0 + 1) * TSIZE,
             (c - c0) * TSIZE:(c - c0 + 1) * TSIZE] = data
    west, north = ox0 + c0 * span, oy0 - r0 * span
    return grid, from_origin(west, north, res, res)


def parseable_height(v):
    try:
        return math.isfinite(float(str(v).split(";")[0])) and float(str(v).split(";")[0]) > 0
    except (ValueError, TypeError):
        return False


def sample_bilinear(grid, transform, xs, ys):
    """Bilinear sample of a north-up grid at NZTM coords."""
    cf = np.clip((xs - transform.c) / transform.a, 0, grid.shape[1] - 1.001)
    rf = np.clip((transform.f - ys) / -transform.e, 0, grid.shape[0] - 1.001)
    c0, r0 = cf.astype(int), rf.astype(int)
    fc, fr = cf - c0, rf - r0
    return ((grid[r0, c0] * (1 - fc) + grid[r0, c0 + 1] * fc) * (1 - fr) +
            (grid[r0 + 1, c0] * (1 - fc) + grid[r0 + 1, c0 + 1] * fc) * fr)


def process_chunk(w, s, e, n, writer):
    try:
        bld = ox.features_from_bbox((w, s, e, n), {"building": True})
    except Exception as err:
        print(f"  chunk ({w:.2f},{s:.2f}): no buildings ({err.__class__.__name__})")
        return 0
    bld = bld[bld.geometry.type == "Polygon"]
    # ways only (relations need member handling; out of scope for this file)
    bld = bld[bld.index.get_level_values("element") == "way"]
    if "height" in bld.columns:
        bld = bld[~bld["height"].map(parseable_height)]
    if bld.empty:
        return 0
    ids = bld.index.get_level_values("id").to_numpy()
    lonlat = np.array([(g.centroid.x, g.centroid.y) for g in bld.geometry])
    bld = bld.to_crs(2193)
    minx, miny, maxx, maxy = bld.total_bounds
    dsm, dsm_tr = mosaic("Auckland_DSM_2024", DSM_LOD, DSM_RES,
                         minx - 20, miny - 20, maxx + 20, maxy + 20)
    dem, dem_tr = mosaic("Auckland_Region_Digital_Elevation_Model__DEM__2024",
                         DEM_LOD, DEM_RES, minx - 40, miny - 40, maxx + 40, maxy + 40)
    labels = rasterize(((g, i + 1) for i, g in enumerate(bld.geometry)),
                       out_shape=dsm.shape, transform=dsm_tr,
                       fill=0, all_touched=False, dtype="uint32")
    m = labels.ravel() > 0
    df = pd.DataFrame({"lbl": labels.ravel()[m], "top": dsm.ravel()[m]})
    agg = df.groupby("lbl")["top"].agg(
        median="median", p90=lambda v: v.quantile(0.9), n="size",
        iqr=lambda v: v.quantile(0.75) - v.quantile(0.25))
    cents = bld.geometry.centroid
    ground = sample_bilinear(dem, dem_tr,
                             cents.x.to_numpy(), cents.y.to_numpy())
    ground = np.maximum(ground, 0.0)
    rows = 0
    for lbl, rec in agg.iterrows():
        i = int(lbl) - 1
        h90 = float(rec["p90"]) - float(ground[i])
        hmed = float(rec["median"]) - float(ground[i])
        if not (2.0 <= h90 <= 350.0) or rec["n"] < 3:
            continue
        writer.writerow(["way", int(ids[i]),
                         round(float(lonlat[i, 0]), 7), round(float(lonlat[i, 1]), 7),
                         round(h90, 1), round(hmed, 1), round(float(ground[i]), 1),
                         int(rec["n"]), round(float(rec["iqr"]), 2), DSM_RES])
        rows += 1
    return rows


def main():
    if len(sys.argv) >= 5:
        w, s, e, n = map(float, sys.argv[1:5])
        out = sys.argv[5] if len(sys.argv) > 5 else "contrib/osm_heights_auckland.csv"
    else:
        w, s, e, n = DEFAULT_BBOX
        out = "contrib/osm_heights_city_centre.csv"
    out = ROOT / out
    out.parent.mkdir(exist_ok=True)
    nx = max(1, math.ceil((e - w) / CHUNK_DEG))
    ny = max(1, math.ceil((n - s) / CHUNK_DEG))
    print(f"bbox ({w}, {s}, {e}, {n}) -> {nx * ny} chunks -> {out.name}")
    total = 0
    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["element", "osmid", "lon", "lat", "height_p90_m",
                         "height_median_m", "ground_m", "n_samples", "iqr_m",
                         "dsm_res_m"])
        for iy in range(ny):
            for ix in range(nx):
                cw, cs = w + ix * CHUNK_DEG, s + iy * CHUNK_DEG
                ce, cn = min(cw + CHUNK_DEG, e), min(cs + CHUNK_DEG, n)
                rows = process_chunk(cw, cs, ce, cn, writer)
                f.flush()
                total += rows
                print(f"  chunk {iy * nx + ix + 1}/{nx * ny}: +{rows} (total {total})",
                      flush=True)
    print(f"wrote {out} ({total} candidate heights)")


if __name__ == "__main__":
    main()
