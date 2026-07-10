# Auckland // Night Grid

[![Watch the tour](https://img.youtube.com/vi/feJJUionzyo/maxresdefault.jpg)](https://youtu.be/feJJUionzyo)

A cinematic, fully self-contained 3D data portrait of central Tāmaki Makaurau
(Auckland, New Zealand) — 61,228 building footprints with LiDAR-measured
heights, 15 m LiDAR terrain, the operative Unitary Plan, tsunami evacuation
zones, and the city's transit networks, rendered as a neon night grid under a
real Matariki sky. Everything ships as **one ~10 MB HTML file** with no
servers, tiles, or API keys.

Built for Matariki week 2026. Every light in the scene is a record: an
OpenStreetMap footprint, a council LiDAR return, a zoning polygon, an
Auckland Transport route.

**▶ Open the live viewer:** <https://amyxqc.github.io/auckland-night-grid/>
(~10 MB, desktop browser recommended) — or download it from the
[v1.0 release](https://github.com/amyxqc/auckland-night-grid/releases/tag/v1.0).

## Highlights

- **Measured heights, honestly labeled** — 319 OSM `height` tags and 1,475
  storey counts are kept; the other 56,005 buildings get heights derived from
  the council's 2024 LiDAR **DSM − DEM** (median sample inside each
  footprint). Hover any building to see its height *and where it came from*.
- **The planning story, evidence-driven** — per-building Unitary Plan zones
  with the official code domain; an intensification-zone highlight; and a
  computed corridor statistic (35% of residential buildings within 150 m of
  an arterial are upzoned vs 6% beyond 300 m), reproduced by two independent
  methods in the validation gate.
- **Real sky** — the star dome runs on local sidereal time, so Matariki (M45,
  at catalogue J2000 positions) rises in the north-east before dawn exactly
  as it does in July; the sun follows the true winter arc.
- **A 19-chapter cinematic tour** with captions sourced from official
  publications (Auckland Transport, City Rail Link Ltd, Eke Panuku,
  Watercare, Auckland Emergency Management), and **in-page video recording**
  up to true 4K with a generative soundtrack (or your own audio file).
- **A validation gate** — 51 checks against ground truths before anything
  ships.

## Repository layout

```
build/
  fetch_*.py            data acquisition (OSM via OSMnx/Overpass; council
                        LERC elevation tiles; see SOURCES.md Table A)
  pack_auckland_dem.py  the packer: reproject → quantize → delta-encode →
                        base64 → inject into the viewer template
  template_dem.html     viewer template (three.js r147 + earcut, injected)
  validate.py           post-build validation gate (run after every pack)
  vendor/               pinned three@0.147.0 + earcut@2.2.4, trimmed to the
                        ten files the packer inlines (see vendor/README.md)
datasets/               raw data (not committed — see SOURCES.md to refetch)
SOURCES.md              full data provenance: acquisition, transformation,
                        encoding tables, method caveats, licenses
AUCKLAND_ADAPTATION.md  build log & decision record
methodology_flowchart.html / .pdf   publishable pipeline diagram
```

## Build

```bash
pip install -r requirements.txt

# 1. fetch raw data into datasets/ (or download the portal files listed in
#    SOURCES.md Table A for the AT / Watercare / tsunami / Unitary Plan layers)
python3 build/fetch_dem_2024.py
python3 build/fetch_dsm_2024.py
python3 build/fetch_roads_hwy.py
python3 build/fetch_power_water.py
python3 build/fetch_parks.py
python3 build/fetch_transit.py
python3 build/fetch_recent_transit.py
python3 build/fetch_zoning.py

# 2. pack the viewer
python3 build/pack_auckland_dem.py

# 3. validate before trusting it
python3 build/validate.py

open auckland-scifi-terrain.html
```

## Data & licenses

Data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
(ODbL) · Auckland Council Open Data, Auckland Transport, Auckland Emergency
Management & Watercare (CC-BY 4.0). Full per-layer provenance, method notes,
and caveats: [SOURCES.md](SOURCES.md).

Code: MIT (see LICENSE). The built HTML embeds the licensed datasets above —
retain the in-app attribution if you redistribute it.

## Acknowledgements

Pipeline concept adapted from Milan Janosov's *"One Prompt, 46,000
Buildings"* Manhattan night-grid, retargeted and substantially extended for
Auckland — see [AUCKLAND_ADAPTATION.md](AUCKLAND_ADAPTATION.md).

Mānawatia a Matariki.
