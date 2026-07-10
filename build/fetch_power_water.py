#!/usr/bin/env python
"""Fetch electricity infrastructure (OSM) and water mains (Watercare open data)
for the Auckland CBD bbox.

Outputs (all EPSG:4326):
- auckland_power_lines.geojson  : power line/minor_line/cable ways
- auckland_power_points.geojson : substations + transformers (points; polys -> centroid)
- auckland_water_pipes.geojson  : Watercare water mains
"""
import json
import requests
import geopandas as gpd
import pandas as pd
import osmnx as ox

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
W, S, E, N = 174.72, -36.90, 174.82, -36.82

# ---------------- power (OSM) ----------------
ox.settings.log_console = False
ox.settings.requests_timeout = 180
ox.settings.cache_folder = f"{ROOT}/cache"

power = ox.features_from_bbox((W, S, E, N), tags={"power": True})

lines = power[power.geometry.type == "LineString"]
lines = lines[lines["power"].isin(["line", "minor_line", "cable"])]
lines = lines[["power", "geometry"]].reset_index(drop=True)
lines.to_file(f"{ROOT}/datasets/auckland_power_lines.geojson", driver="GeoJSON")
print(f"power lines: {len(lines)}  ({lines['power'].value_counts().to_dict()})")

pts = power[power["power"].isin(["substation", "transformer"])].copy()
pts["geometry"] = pts.geometry.apply(
    lambda g: g if g.geom_type == "Point" else g.centroid)
pts = pts[["power", "geometry"]].reset_index(drop=True)
pts.to_file(f"{ROOT}/datasets/auckland_power_points.geojson", driver="GeoJSON")
print(f"power points: {len(pts)}  ({pts['power'].value_counts().to_dict()})")

# ---------------- water mains (Watercare) ----------------
SVC = ("https://wslgis.water.co.nz/arcgis/rest/services/Services/"
       "WaterComb/MapServer/4/query")

# step 1: all matching OBJECTIDs (offset pagination 400s on this server)
env = {
    "geometry": json.dumps({"xmin": W, "ymin": S, "xmax": E, "ymax": N,
                            "spatialReference": {"wkid": 4326}}),
    "geometryType": "esriGeometryEnvelope",
    "inSR": 4326,
    "spatialRel": "esriSpatialRelIntersects",
}
r = requests.get(SVC, params={**env, "where": "1=1",
                              "returnIdsOnly": "true", "f": "json"}, timeout=180)
r.raise_for_status()
ids = sorted(r.json()["objectIds"] or [])
id_field = r.json().get("objectIdFieldName", "OBJECTID")
print(f"  water pipes: {len(ids)} ids in bbox")

# step 2: fetch geometry in OBJECTID chunks; maxAllowableOffset flattens the
# true-curve geometries that make f=geojson fail; split-and-skip any bad chunk
frames, skipped = [], 0

def fetch_range(lo, hi, depth=0):
    global skipped
    r = requests.get(SVC, params={
        "where": f"{id_field}>={lo} AND {id_field}<={hi}",
        **env, "outSR": 4326, "outFields": "*", "f": "geojson",
        "maxAllowableOffset": 0.00001,   # ~1 m: server generalizes, curves flatten
    }, timeout=180)
    r.raise_for_status()
    gj = r.json()
    if "error" in gj:
        if hi - lo < 25 or depth > 12:
            skipped += hi - lo + 1
            return
        mid = (lo + hi) // 2
        fetch_range(lo, mid, depth + 1)
        fetch_range(mid + 1, hi, depth + 1)
        return
    feats = gj.get("features", [])
    if feats:
        frames.append(gpd.GeoDataFrame.from_features(feats, crs=4326))

CHUNK = 800
for i in range(0, len(ids), CHUNK):
    chunk = ids[i:i + CHUNK]
    fetch_range(chunk[0], chunk[-1])
    print(f"  water pipes: fetched {sum(len(f) for f in frames)} ...", flush=True)
if skipped:
    print(f"  NOTE: skipped ~{skipped} unfetchable ids")

pipes = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326)
pipes = pipes[pipes.geometry.type.isin(["LineString", "MultiLineString"])]
print(f"water pipes: {len(pipes)} features")
print("fields:", [c for c in pipes.columns if c != "geometry"][:20])
pipes.to_file(f"{ROOT}/datasets/auckland_water_pipes.geojson", driver="GeoJSON")
print("wrote auckland_water_pipes.geojson")
