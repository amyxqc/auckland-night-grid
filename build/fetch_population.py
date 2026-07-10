#!/usr/bin/env python
"""Fetch the Stats NZ 250 m population grid (layer 119709) for the study area.

Layer: "New Zealand population grid 250 metre" on datafinder.stats.govt.nz —
annual estimated resident population (ERP) per 250 m national-grid cell,
fields PopEst2022..PopEst2025. SA1 estimates are spread to dwelling point
locations (Statistical Location Register) and summed per cell; Stats NZ notes
these are a customised dataset, NOT official statistics.

Auth: a free Stats NZ Datafinder API key, from the STATSNZ_API_KEY env var
or --key. The layer's point-query API (services/query/v1/vector.json) returns
only the nearest few cells per call, so we use the WFS endpoint with the same
key and pull the whole study-area bbox in one request.

Output: datasets/population_grid_250m.geojson (EPSG:4326)
"""
import os
import sys
import requests
import geopandas as gpd

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
W, S, E, N = 174.72, -36.90, 174.82, -36.82
LAYER = 119709

key = os.environ.get("STATSNZ_API_KEY", "")
for i, a in enumerate(sys.argv):
    if a == "--key" and i + 1 < len(sys.argv):
        key = sys.argv[i + 1]
assert key, "provide a Stats NZ Datafinder API key via STATSNZ_API_KEY or --key"

url = f"https://datafinder.stats.govt.nz/services;key={key}/wfs"
base = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": f"layer-{LAYER}", "outputFormat": "json",
        "srsName": "EPSG:4326", "count": "10000"}

# WFS 2.0 axis order for EPSG:4326 is lat,lon on some servers and lon,lat on
# others — try both and keep whichever actually returns grid cells
gdf = None
for bbox in (f"{S},{W},{N},{E},EPSG:4326", f"{W},{S},{E},{N},EPSG:4326"):
    r = requests.get(url, params={**base, "bbox": bbox}, timeout=300)
    if r.status_code != 200:
        print(f"bbox {bbox}: HTTP {r.status_code}: {r.text[:200]}")
        continue
    feats = r.json().get("features", [])
    print(f"bbox {bbox}: {len(feats)} cells")
    if len(feats) > 100:
        gdf = gpd.GeoDataFrame.from_features(feats, crs=4326)
        break
assert gdf is not None, "no cells returned — check the API key and layer id"

pop_cols = [c for c in gdf.columns if c.lower().startswith("popest")]
assert pop_cols, f"no PopEst fields; got {list(gdf.columns)}"
gdf = gdf[pop_cols + ["geometry"]]
gdf.to_file(f"{ROOT}/datasets/population_grid_250m.geojson", driver="GeoJSON")
for c in sorted(pop_cols):
    print(f"{c}: total {int(gdf[c].sum()):,}")
print(f"wrote datasets/population_grid_250m.geojson ({len(gdf)} cells)")
