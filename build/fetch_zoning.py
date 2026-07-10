#!/usr/bin/env python
"""Fetch Auckland Unitary Plan Base Zone polygons for the CBD bbox.

Source: Auckland Council Open Data (CC-BY-4.0)
https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Unitary_Plan_Base_Zone/FeatureServer
Paginated GeoJSON envelope query -> auckland_zoning.geojson (EPSG:4326).
"""
import json
import requests
import geopandas as gpd
import pandas as pd

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
SVC = ("https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/"
       "Unitary_Plan_Base_Zone/FeatureServer/0/query")
W, S, E, N = 174.72, -36.90, 174.82, -36.82

frames, offset = [], 0
while True:
    r = requests.get(SVC, params={
        "where": "1=1",
        "geometry": json.dumps({"xmin": W, "ymin": S, "xmax": E, "ymax": N,
                                "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326, "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "*", "f": "geojson",
        "resultOffset": offset, "resultRecordCount": 2000,
    }, timeout=120)
    r.raise_for_status()
    gj = r.json()
    feats = gj.get("features", [])
    if not feats:
        break
    frames.append(gpd.GeoDataFrame.from_features(feats, crs=4326))
    offset += len(feats)
    if not gj.get("properties", {}).get("exceededTransferLimit", False) and \
       not gj.get("exceededTransferLimit", False):
        break

zones = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326)
print(f"fetched {len(zones)} zone polygons")
print("fields:", [c for c in zones.columns if c != "geometry"])
# find the descriptive zone-name field
name_col = next((c for c in zones.columns if c.upper() in
                 ("ZONE_RESOLUTION", "ZONE_DESCRIPTION", "ZONE_NAME", "ZONE")), None)
print("zone name field:", name_col)
if name_col:
    print(zones[name_col].value_counts().head(15).to_string())
zones.to_file(f"{ROOT}/datasets/auckland_zoning.geojson", driver="GeoJSON")
print(f"wrote auckland_zoning.geojson")
