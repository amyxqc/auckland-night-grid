#!/usr/bin/env python
"""Fetch the Auckland Council 2024 LiDAR DSM (top-of-surface) for the CBD bbox.

Source: Auckland Council Open Data (CC-BY-4.0), tiled image service (LERC2D):
.../Auckland_DSM_2024/ImageServer  — same scheme as the DEM service.

Fetched at LOD 8 (2 m) so building footprints get enough samples for robust
per-building height medians (DSM − ground). Writes auckland_dsm_2024.tif.
"""
import numpy as np
import requests
import lerc
import rasterio
from rasterio.transform import from_origin

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
SVC = ("https://tiledimageservices1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/"
       "Auckland_DSM_2024/ImageServer")
OX, OY = -4020763.26772284, 19997963.9429363
LOD, RES, TSIZE = 8, 2.0, 256
SPAN = RES * TSIZE

X0, Y0, X1, Y1 = 1753230 - 200, 5914628 - 200, 1762278 + 200, 5923718 + 200

c0, c1 = int((X0 - OX) // SPAN), int((X1 - OX) // SPAN)
r0, r1 = int((OY - Y1) // SPAN), int((OY - Y0) // SPAN)
ncols, nrows = c1 - c0 + 1, r1 - r0 + 1
print(f"fetching {nrows} x {ncols} = {nrows * ncols} tiles at LOD {LOD} ({RES:.0f} m)")

mosaic = np.zeros((nrows * TSIZE, ncols * TSIZE), np.float32)
sess = requests.Session()
got = 0
for r in range(r0, r1 + 1):
    for c in range(c0, c1 + 1):
        resp = sess.get(f"{SVC}/tile/{LOD}/{r}/{c}", timeout=120)
        if resp.status_code != 200 or not resp.content:
            continue
        code, data, mask = lerc.decode(resp.content)
        assert code == 0
        if mask is not None:
            data = np.where(mask, data, 0.0)
        i, j = (r - r0) * TSIZE, (c - c0) * TSIZE
        mosaic[i:i + TSIZE, j:j + TSIZE] = data
        got += 1
    print(f"  row {r - r0 + 1}/{nrows} done ({got} tiles)", flush=True)

print(f"got {got}/{nrows * ncols} tiles, surface {mosaic.min():.1f}..{mosaic.max():.1f} m")
west, north = OX + c0 * SPAN, OY - r0 * SPAN
with rasterio.open(
        f"{ROOT}/datasets/auckland_dsm_2024.tif", "w", driver="GTiff",
        height=mosaic.shape[0], width=mosaic.shape[1], count=1, dtype="float32",
        crs="EPSG:2193", transform=from_origin(west, north, RES, RES),
        compress="deflate") as dst:
    dst.write(mosaic, 1)
print(f"wrote auckland_dsm_2024.tif  ({mosaic.shape[1]} x {mosaic.shape[0]} @ {RES:.0f} m)")
