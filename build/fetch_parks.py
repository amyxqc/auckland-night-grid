#!/usr/bin/env python
"""Fetch parks / green space polygons and individual trees for the Auckland
CBD bbox from OSM, for the night-grid visualization.

Outputs:
- auckland_parks.geojson : green-space polygons (leisure/landuse/natural)
- auckland_trees.geojson : individual tree points (natural=tree)
"""
import osmnx as ox

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
ox.settings.log_console = False
ox.settings.requests_timeout = 180
ox.settings.cache_folder = f"{ROOT}/cache"

bbox = (174.72, -36.90, 174.82, -36.82)  # (west, south, east, north)

# green-space polygons
green = ox.features_from_bbox(bbox, tags={
    "leisure": ["park", "garden", "recreation_ground", "golf_course"],
    "landuse": ["grass", "recreation_ground", "meadow", "forest", "cemetery"],
    "natural": ["wood", "scrub", "grassland"],
})
green = green[green.geometry.type.isin(["Polygon", "MultiPolygon"])]
cols = [c for c in ["name", "leisure", "landuse", "natural"] if c in green.columns]
green = green[cols + ["geometry"]].reset_index(drop=True)
green.to_file(f"{ROOT}/datasets/auckland_parks.geojson", driver="GeoJSON")
print(f"green polygons: {len(green)}")
named = green[green["name"].notna()]["name"]
for probe in ["Victoria Park", "Albert Park", "Auckland Domain", "Western Springs",
              "Cornwall Park", "Mount Eden Domain", "Basque Park"]:
    hit = named[named.str.contains(probe.split()[0], case=False, na=False)]
    mark = "FOUND" if named.str.contains(probe, case=False, na=False).any() else "  -  "
    print(f"  {mark}  {probe}")

# individual trees
trees = ox.features_from_bbox(bbox, tags={"natural": "tree"})
trees = trees[trees.geometry.type == "Point"].reset_index(drop=True)
trees[["geometry"]].to_file(f"{ROOT}/datasets/auckland_trees.geojson", driver="GeoJSON")
print(f"tree points: {len(trees)}")
