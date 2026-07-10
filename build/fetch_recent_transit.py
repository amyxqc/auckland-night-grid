#!/usr/bin/env python
"""Fetch the recent-transit layers from OSM for the CBD bbox:

- auckland_crl.geojson  City Rail Link tunnel alignment (rail/subway, tunnel=yes,
  name-filtered to CRL where tagged; falls back to all CBD rail tunnels)
- auckland_bus.geojson  route=bus relations — drawn additively in the viewer so
  corridors served by many routes glow brighter (a frequency heat map for free)
"""
import osmnx as ox

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
ox.settings.log_console = False
ox.settings.requests_timeout = 240
ox.settings.cache_folder = f"{ROOT}/cache"
BBOX = (174.72, -36.90, 174.82, -36.82)

LINES = ("LineString", "MultiLineString")

rail = ox.features_from_bbox(BBOX, {"railway": ["rail", "subway"]})
rail = rail[rail.geometry.type.isin(LINES)]
# select by NAME across all rail ways, tunnel or not: the Maungawhau portal
# tracks are named "City Rail Link … Main" but tagged tunnel=no, so a
# tunnel-first filter stops ~160 m short of the station (found via QA map)
crl = rail[rail.get("name").astype(str)
           .str.contains("City Rail Link", case=False, na=False)]
if crl.empty:
    print("no name-tagged CRL ways; keeping all rail tunnels in bbox")
    crl = rail[rail.get("tunnel").astype(str).isin(("yes", "building_passage"))]
n_tun = int(crl.get("tunnel").astype(str).isin(("yes", "building_passage")).sum())
crl = crl.reset_index(drop=True)[["geometry"]]
crl.to_file(f"{ROOT}/datasets/auckland_crl.geojson", driver="GeoJSON")
print(f"CRL: {len(crl)} named ways ({n_tun} tunnel, {len(crl) - n_tun} surface/portal)")

# bus route relations via raw Overpass (osmnx's features API skips route
# relations); keeping one line per (relation, member way) preserves route
# multiplicity, so overlapping routes stack additively in the viewer
import requests
import geopandas as gpd
from shapely.geometry import LineString, box

W, S, E, N = BBOX
# server-side geometry clip keeps the response small enough to not time out
q = f'[out:json][timeout:240];rel["route"="bus"]({S},{W},{N},{E});out geom({S},{W},{N},{E});'
resp = None
for host in ("https://overpass.kumi.systems/api/interpreter",
             "https://overpass-api.de/api/interpreter"):
    try:
        resp = requests.post(host, data=q.encode(),
                             headers={"Content-Type": "text/plain; charset=utf-8",
                                      "User-Agent": "auckland-night-grid/1.0 (research viz)"},
                             timeout=300)
        resp.raise_for_status()
        break
    except Exception as e:
        print(f"{host}: {e.__class__.__name__}, trying next mirror")
        resp = None
assert resp is not None, "all Overpass mirrors failed"
clip = box(W, S, E, N)
lines, nrel = [], 0
for el in resp.json().get("elements", []):
    if el.get("type") != "relation":
        continue
    nrel += 1
    for m in el.get("members", []):
        geom = m.get("geometry")
        if m.get("type") != "way" or not geom or len(geom) < 2:
            continue
        # clipped output marks out-of-bbox vertices as null — split into runs
        run = []
        for p in geom + [None]:
            if p is not None:
                run.append((p["lon"], p["lat"]))
                continue
            if len(run) > 1:
                g = LineString(run).intersection(clip)
                for part in (g.geoms if g.geom_type == "MultiLineString" else [g]):
                    if part.geom_type == "LineString" and len(part.coords) > 1:
                        lines.append(part)
            run = []
bus = gpd.GeoDataFrame(geometry=lines, crs=4326)
bus.to_file(f"{ROOT}/datasets/auckland_bus.geojson", driver="GeoJSON")
print(f"bus routes: {nrel} relations, {len(bus)} clipped member segments")
