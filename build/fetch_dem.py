#!/usr/bin/env python
"""Fetch a Copernicus GLO-30 DEM clip covering the Auckland CBD bbox.

Source: Copernicus DSM GLO-30 (30 m), AWS public bucket, no API key.
The bbox (174.72..174.82 E, -36.901..-36.82 S) lies wholly inside tile S37/E174.
Reads only the needed window remotely via GDAL /vsicurl and writes a small
clipped GeoTIFF in EPSG:4326 (same as the OSM data).
"""
import os
import rasterio
from rasterio.windows import from_bounds

# read remote COG efficiently
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
TILE = ("https://copernicus-dem-30m.s3.amazonaws.com/"
        "Copernicus_DSM_COG_10_S37_00_E174_00_DEM/"
        "Copernicus_DSM_COG_10_S37_00_E174_00_DEM.tif")

# bbox + ~500 m buffer so edge buildings can still sample ground
BUF = 0.006
W, S, E, N = 174.72 - BUF, -36.901 - BUF, 174.82 + BUF, -36.82 + BUF

out = f"{ROOT}/datasets/auckland_dem.tif"
url = f"/vsicurl/{TILE}"

with rasterio.open(url) as src:
    print(f"source: GLO-30  crs={src.crs}  full shape={src.shape}  res={src.res}")
    win = from_bounds(W, S, E, N, transform=src.transform)
    data = src.read(1, window=win)
    win_transform = src.window_transform(win)
    profile = src.profile.copy()
    profile.update(driver="GTiff", height=data.shape[0], width=data.shape[1],
                   transform=win_transform, compress="deflate")

with rasterio.open(out, "w", **profile) as dst:
    dst.write(data, 1)

import numpy as np
valid = data[np.isfinite(data)]
print(f"clip: shape={data.shape}  ({data.shape[1]}x{data.shape[0]} px)")
print(f"elevation  min={valid.min():.1f} m  max={valid.max():.1f} m  "
      f"mean={valid.mean():.1f} m")
print(f"wrote {out}  ({os.path.getsize(out)/1e3:.0f} KB)")
