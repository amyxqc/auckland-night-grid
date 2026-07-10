#!/usr/bin/env python
"""Fetch transit-network layers for the CBD bbox from OSM:

- auckland_rail.geojson      railway=rail/light_rail lines (Western/Southern/Eastern lines)
- auckland_ferry_routes.geojson  ways tagged route=ferry (harbour crossings)
- auckland_cycleways.geojson highway=cycleway dedicated cycle paths
"""
import osmnx as ox

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
ox.settings.log_console = False
ox.settings.requests_timeout = 180
ox.settings.cache_folder = f"{ROOT}/cache"

BBOX = (174.72, -36.90, 174.82, -36.82)  # (west, south, east, north)

def fetch_lines(tags, name, path):
    try:
        g = ox.features_from_bbox(BBOX, tags)
    except Exception as e:  # no features found raises
        print(f"{name}: none found ({e.__class__.__name__})")
        import geopandas as gpd
        gpd.GeoDataFrame(geometry=[], crs=4326).to_file(path, driver="GeoJSON")
        return
    g = g[g.geometry.type.isin(["LineString", "MultiLineString"])][["geometry"]]
    g = g.reset_index(drop=True)
    g.to_file(path, driver="GeoJSON")
    print(f"{name}: {len(g)} lines")

fetch_lines({"railway": ["rail", "light_rail", "subway"]}, "rail",
            f"{ROOT}/datasets/auckland_rail.geojson")
fetch_lines({"route": "ferry"}, "ferry routes",
            f"{ROOT}/datasets/auckland_ferry_routes.geojson")
fetch_lines({"highway": "cycleway"}, "cycleways",
            f"{ROOT}/datasets/auckland_cycleways.geojson")
