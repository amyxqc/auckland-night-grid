#!/usr/bin/env python
"""Re-export the Auckland drivable road network WITH the OSM `highway`
classification, so the visualization can render major roads differently.

Same bbox/graph as the original export (hits the OSMnx cache), but keeps the
`highway` column that the first export dropped. Writes a NEW file
(auckland_roads_hwy.geojson); the original auckland_roads.geojson is untouched.
"""
import osmnx as ox

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])

ox.settings.log_console = False
ox.settings.requests_timeout = 180
ox.settings.cache_folder = f"{ROOT}/cache"

bbox = (174.72, -36.90, 174.82, -36.82)  # (west, south, east, north)
roads = ox.graph_from_bbox(bbox, network_type="drive")
nodes, edges = ox.graph_to_gdfs(roads)
edges = edges.reset_index()

# highway may be a list for merged edges -> keep as semicolon string
edges["highway"] = edges["highway"].apply(
    lambda v: ";".join(v) if isinstance(v, list) else str(v))

out = edges[["highway", "geometry"]]
out.to_file(f"{ROOT}/datasets/auckland_roads_hwy.geojson", driver="GeoJSON")
print(f"saved {len(out)} edges with highway tags")
print(out["highway"].value_counts().head(15).to_string())
