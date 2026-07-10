#!/usr/bin/env python
"""Fetch the Auckland Council 2024 LiDAR DEM for the CBD bbox.

Source: Auckland Council Open Data (CC-BY-4.0), tiled image service (LERC2D):
https://tiledimageservices1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/
Auckland_Region_Digital_Elevation_Model__DEM__2024/ImageServer

The service is TilesOnly (no exportImage), so we mosaic LERC elevation tiles
at LOD 6 (8 m) — plenty under the 15 m packing grid — and write a north-up
GeoTIFF in EPSG:2193: auckland_dem_2024.tif.
"""
import math
import numpy as np
import requests
import lerc
import rasterio
from rasterio.transform import from_origin

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
SVC = ("https://tiledimageservices1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/"
       "Auckland_Region_Digital_Elevation_Model__DEM__2024/ImageServer")
OX, OY = -4020763.26772284, 19997963.9429363   # tile origin (NZTM)
LOD, RES, TSIZE = 6, 8.0, 256
SPAN = RES * TSIZE

# buildings bbox (NZTM) + 500 m — matches pack_auckland_dem.py's terrain buffer
X0, Y0, X1, Y1 = 1753230 - 500, 5914628 - 500, 1762278 + 500, 5923718 + 500

c0, c1 = int((X0 - OX) // SPAN), int((X1 - OX) // SPAN)
r0, r1 = int((OY - Y1) // SPAN), int((OY - Y0) // SPAN)
ncols, nrows = c1 - c0 + 1, r1 - r0 + 1
print(f"fetching {nrows} x {ncols} tiles at LOD {LOD} ({RES:.0f} m)")

mosaic = np.zeros((nrows * TSIZE, ncols * TSIZE), np.float32)
got = 0
for r in range(r0, r1 + 1):
    for c in range(c0, c1 + 1):
        resp = requests.get(f"{SVC}/tile/{LOD}/{r}/{c}", timeout=120)
        if resp.status_code != 200 or not resp.content:
            print(f"  tile {r}/{c}: missing ({resp.status_code}), zero-filled")
            continue
        code, data, mask = lerc.decode(resp.content)
        assert code == 0, f"lerc decode failed for tile {r}/{c}"
        if mask is not None:
            data = np.where(mask, data, 0.0)
        i, j = (r - r0) * TSIZE, (c - c0) * TSIZE
        mosaic[i:i + TSIZE, j:j + TSIZE] = data
        got += 1
print(f"got {got}/{nrows * ncols} tiles, elev {mosaic.min():.1f}..{mosaic.max():.1f} m")

west, north = OX + c0 * SPAN, OY - r0 * SPAN
with rasterio.open(
        f"{ROOT}/datasets/auckland_dem_2024.tif", "w", driver="GTiff",
        height=mosaic.shape[0], width=mosaic.shape[1], count=1, dtype="float32",
        crs="EPSG:2193", transform=from_origin(west, north, RES, RES),
        compress="deflate") as dst:
    dst.write(mosaic, 1)
print(f"wrote auckland_dem_2024.tif  ({mosaic.shape[1]} x {mosaic.shape[0]} @ {RES:.0f} m)")
