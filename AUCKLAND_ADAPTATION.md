# Adapting the "46,000 Buildings" Night-Grid Visualization to Auckland

Adaptation notes for building the cinematic sci-fi 3D city visualization from
[Milan Janosov — *One Prompt, 46,000 Buildings*](https://milanjanosov.substack.com/p/one-prompt-46000-buildings-my-first),
originally written for **Manhattan**, retargeted to **Auckland, New Zealand**.

The core pipeline (pack GeoJSON → typed arrays → inline three.js/earcut → baked-shaded merged
mesh → neon road grid → bloom + sci-fi shaders) is unchanged. What changes is everything driven
by **where** and **what** the city is: Auckland is low-rise, suburban, and sprawled, sits in a
different hemisphere and projection, and has almost no height attribution. This document records
those differences and the decisions made because of them.

---

## 1. TL;DR — what differs from the Manhattan guide

| Dimension | Manhattan (guide) | Auckland (this build) |
|---|---|---|
| Buildings | ~46,000 | **61,228** (61,203 Polygon + 25 MultiPolygon) |
| Road edges | ~10,000 | **8,477** LineStrings |
| Source CRS | EPSG:32618 (UTM 18N, meters) | **EPSG:4326 (WGS84 degrees)** — must reproject |
| Working CRS | already metric | **EPSG:2193 (NZTM2000, meters)** via `to_crs(2193)` |
| Height coverage | ~96% | **~2.9% from OSM tags** → **94.4% after LiDAR-DSM derivation** (§11) |
| Urban form | dense, gridded, high-rise | low-rise, organic, **suburban sprawl** |
| Missing-height default | 8 m | **4 m** (single-storey assumption) |
| Output HTML size | ~4–5 MB | **4.83 MB** (delta-packing keeps 61k buildings compact) |

---

## 2. Projection differences

**The guide's data was already in projected meters** (UTM zone 18N, EPSG:32618), so its packing
script could quantize coordinates directly. **Auckland OSM data comes out of OSMnx in EPSG:4326
(lon/lat degrees)** and *cannot* be quantized as-is:

- Degrees are not metric and are **anisotropic** at this latitude. Near −36.8° S,
  1° longitude ≈ 89 km but 1° latitude ≈ 111 km. Treating degrees as planar meters would
  **stretch the city ~25% along the east–west axis** (1° lon covers less ground than 1° lat,
  so equal-unit plotting exaggerates E–W extent — aspect ratio off by 111/89 ≈ 1.25) and make
  the decimeter quantization meaningless.
- **Fix:** reproject both layers to **EPSG:2193 — NZGD2000 / New Zealand Transverse Mercator
  (NZTM2000)** before computing the shared origin and quantizing:

  ```python
  buildings = buildings.to_crs(2193)
  roads     = roads.to_crs(2193)
  ```

  NZTM2000 is the national standard grid for mainland NZ, in meters, low distortion across the
  whole country. (EPSG:32760 / UTM 60S would also work; NZTM is the conventional choice.)

- **Hemisphere note:** Auckland is in the **southern hemisphere**, so latitudes are negative and
  NZTM northings are large positive values that *increase northward* (same handedness as UTM).
  The guide's ground-plane mapping `(x, y) → (x, −y)` with height on `+Y` still holds — projection
  handedness is unchanged; only the numeric origin differs. The shared min-x/min-y origin is taken
  from the **projected** building bounds, and roads reuse it.

- **Quantization headroom:** the CBD extract is ~9 km × ~9 km. In decimeters that is ~90,000 units,
  comfortably inside Int32 for absolute first-vertices and Int16 for per-vertex deltas (short
  building edges). Long road segments that would overflow an Int16 delta are subdivided, exactly
  as in the guide.

---

## 3. Urban-form differences (Manhattan vs Auckland)

This is the difference that most changes how the result *looks*, and why several parameters were
retuned rather than copied.

**Manhattan** is one of the densest, most vertical urban forms on Earth: a compact gridded island
of predominantly mid- and high-rise towers, with near-complete height attribution. The guide's
color ramp, fog, and camera are tuned for a dramatic, uniformly tall skyline.

**Auckland** is the opposite: a **low-rise, car-oriented, sprawling** city. The consequences:

1. **Footprint count is high but heights are low and uniform.** 61k buildings — *more* than
   Manhattan — but the overwhelming majority are detached suburban houses of 1–2 storeys. Real
   verticality is confined to a small CBD core plus the lone Sky Tower (328 m). The "skyline"
   is a *local event*, not a city-wide texture.

2. **Height data is almost absent (~2.9% vs ~96%).** OSM contributors have attributed height to
   only 320 buildings (`height`) and 1,634 (`building:levels`). See §4 for how this is handled.
   In Manhattan the height ramp does the visual work everywhere; in Auckland it only engages on
   ~1,800 buildings, so the *baseline* had to be lowered to keep the ramp meaningful (§4).

3. **Road network is organic, not gridded.** Manhattan's regular grid makes the neon `LineSegments`
   read as a crisp lattice. Auckland's 8,477 edges are curvilinear and branching (isthmus
   geography, cul-de-sacs, motorways), so the pink grid reads as an **organic web / circulatory
   system** rather than a lattice. This is left as-is — it is an accurate and attractive portrait
   of the actual street form — but it is a deliberately different aesthetic from the guide's.

4. **The "hero" shifts from skyline to fabric.** Because most of the frame is a low carpet, the
   compelling content is the **texture of the urban fabric** (footprint density, street web,
   the CBD/Sky Tower spike) rather than a wall of towers. Camera framing and the CBD's position
   in the bounding box matter more than in Manhattan.

### Optional urban-form tuning (not applied; honest-data build)
If a more Manhattan-like skyline is ever wanted *without* fabricating heights, candidate tweaks —
all explicitly declined for this build in favor of data honesty — would be: estimate height from
footprint area, weight the camera toward the CBD, or color by footprint area instead of height.
Recorded here only so the trade-off is documented.

---

## 4. Height handling — the central adaptation

Because ~97% of Auckland buildings have no height, the guide's rules would render almost the
entire city at the single 8 m default, flattening it into a near-uniform navy carpet and leaving
the log color ramp (designed for a 6 m → 320 m spread) essentially unused.

**Decision: keep real heights only — no synthesized or estimated heights — but lower the
missing-height baseline from 8 m to 4 m.** The rule:

```
h = float(height.split(";")[0])   if height present        # ~0.5%
  = building:levels * 3.2          elif levels present       # ~2.7%
  = 4.0                            otherwise                 # ~97%  (single-storey assumption)
```

Walls also use 4 m when height ≤ 0.5. The color ramp is left **exactly** as specified.

**Why this works:** at 4 m the unattributed carpet clamps to the deepest navy stop (`#1b2b4a`),
while the ~1,800 buildings with real data — mid-rises at 12–35 m up to Sky Tower at 328 m — rise
visibly above it and climb the cyan→white ramp. The result is honest (nothing invented) yet still
cinematic: a dark low-rise sea with the CBD and Sky Tower glowing above it.

- **Median real height:** 12 m. **Max:** 328 m (Sky Tower). **Min:** 0 m.
- The log ramp `t = clamp(ln(max(h,6)/6)/ln(320/6), 0, 1)` means the 4 m carpet and any ≤6 m
  building both sit at `t=0`; differentiation only begins above 6 m — appropriate here.

---

## 5. Data acquisition — Auckland-specific gotchas

How the two source files were produced with OSMnx, and pitfalls that do **not** arise for the
guide's pre-packaged Manhattan data:

- **Use a bounding box, not a place name.** `features_from_place("Auckland, New Zealand", …)`
  resolves to the entire **Auckland Region** (a huge administrative area) — the Overpass query is
  throttled/timed out (429/504) and retries forever. `features_from_place("Auckland Central, …")`
  fails differently: Nominatim geocodes it to a **point**, not a polygon, raising `TypeError`.
  Both are avoided by querying an explicit CBD bounding box:

  ```python
  bbox = (174.72, -36.90, 174.82, -36.82)          # (west, south, east, north)
  buildings = ox.features_from_bbox(bbox, tags={"building": True})
  roads     = ox.graph_from_bbox(bbox, network_type="drive")
  ```

- Set `ox.settings.log_console = True` and `ox.settings.requests_timeout = 180` so large downloads
  show progress instead of appearing to hang, and don't die on a slow-but-valid response.
- Roads are exported from the OSMnx graph via `graph_to_gdfs(...)` → edges → GeoJSON; the export
  here carries **geometry only** (no `u`/`v`/`highway`/`name`/`length`), which is sufficient since
  the visualization draws road geometry alone.

---

## 6. Downstream parameters worth re-checking for Auckland

Copied from the guide but flagged because the flatter, differently-scaled city can warrant
adjustment (defaults kept unless noted):

- **Fog (7000 → 17000 m)** and **camera (2600, 2100, 3400)**: the CBD extract is ~9 km across, a
  similar order to Manhattan, so these remain reasonable. Because Auckland is flatter, a slightly
  lower camera elevation shows more of the street web and less empty sky if desired.
- **Bloom (strength 0.85 / threshold 0.55)**: with fewer tall bright roofs, most bloom comes from
  the road grid and the CBD; values are kept, but the perceived glow is concentrated differently.
- **Triangle count: 1.43 M measured** (1,037,422 wall + 396,426 roof) — slightly above the guide's
  0.9–1.3 M estimate because Auckland has *more* buildings (61k vs 46k), even though each footprint
  is individually simpler (mostly convex rectangles). Still one merged mesh / one draw call, and
  1.4 M triangles is comfortable on any modern GPU.

---

## 7. Known limitations

- **Flat ground (no terrain).** Every building base is planted at `y = 0`; there is no elevation
  model. The source GeoJSON is 2D (footprints + a `height` *attribute*, which is height above the
  building's own base, not ground elevation), so nothing in the pipeline offsets bases by terrain.
  This matters more for Auckland than Manhattan: Auckland is a **hilly volcanic isthmus** (~50
  cones, e.g. Mt Eden ~196 m, One Tree Hill ~182 m; the CBD climbs steeply from the waterfront),
  and flattening loses exactly that relief. **Addressed in the terrain iteration — see §9**; the
  flat build is kept as-is for comparison.

## 8. Files (all built and verified)

- `auckland_buildings.geojson`, `auckland_roads.geojson` — source data (EPSG:4326).
- `build/pack_auckland.py` — reproject → quantize → base64 typed-array packer + HTML assembler.
- `build/template.html` — HTML/JS/shader shell (libs + payload injected at pack time).
- `build/smoke_test.js` — Node headless verifier (26 checks; all pass).
- `build/vendor/` — pinned three@0.147.0 + earcut@2.2.4, trimmed to the files the packer inlines (see `build/vendor/README.md`).
- `auckland-scifi.html` — **flat-ground deliverable, 4.83 MB, ~1.43 M triangles.**
- `build/fetch_dem.py`, `auckland_dem.tif` — DEM fetch + clip (see §9).
- `build/pack_auckland_dem.py`, `build/template_dem.html` — terrain-aware packer + viewer (§9).
- `auckland-scifi-terrain.html` — **terrain deliverable, 5.61 MB** (§9).

---

## 9. Terrain iteration — giving Auckland its hills back

The second build (`auckland-scifi-terrain.html`) removes the flat-ground limitation of §7 by
sampling a DEM. Both deliverables are kept: the flat build matches the guide exactly; the terrain
build is the Auckland-appropriate one.

### DEM source: Copernicus GLO-30

- **What:** Copernicus DSM GLO-30, 30 m global elevation, read from the public AWS bucket
  (`copernicus-dem-30m.s3.amazonaws.com`) — free, **no API key**, and the entire study area sits
  in a single 1°×1° tile (`S37_00_E174_00`).
- **How:** `build/fetch_dem.py` opens the remote COG via GDAL `/vsicurl` and reads *only* the
  bbox window (+~500 m buffer), writing a 356 KB clip → `auckland_dem.tif` (EPSG:4326, 403×335 px).
- **Verified against landmarks:** CBD waterfront 3.0 m, Sky Tower base 42.2 m, Mt Eden 161.7 m,
  One Tree Hill 168.4 m (clip range −4.2 → 194.6 m). Cone summits read ~15–25 m low because 30 m
  cells smooth sharp volcanic peaks — acceptable for a stylized viz.
- **DSM-vs-DTM caveat:** GLO-30 is a *surface* model (includes tree/building tops), not bare
  earth. Samples here look like clean terrain, but the rigorous upgrade is **LINZ's 1 m Auckland
  LiDAR DTM** (requires a LINZ API key). Recorded as a future refinement, not a blocker.

### Pipeline changes (`pack_auckland.py` → `pack_auckland_dem.py`)

1. **One reprojection, then pure array math.** The DEM clip is resampled once (bilinear) onto a
   regular **30 m north-up NZTM (EPSG:2193) grid** — the same meter space as the packed geometry —
   so every subsequent elevation lookup is a bilinear interpolation into a NumPy array, with no
   per-point CRS transforms. Sea values are clamped to 0.
2. **Buildings — one base elevation per building** (`bBase`, Float32 × 61,228), sampled at the
   footprint **centroid**. Each building is a flat pad at its own elevation: walls run from
   `base − 6 m` up to `base + height`, roofs at `base + height`. The 6 m **sink** hides gaps where
   a footprint spans a slope steeper than one sample can represent (30 m cells vs ~10–20 m
   footprints). Per-vertex sloped bases were rejected as visual noise at this DEM resolution.
   *(Superseded by full columns in §10.1.)*
3. **Roads — per-vertex elevation** (`rElev`, Int16 decimeters × 59,350), sampled *after*
   dedupe/subdivision so every packed vertex gets a value; the neon web drapes over the relief at
   +0.6 m.
4. **Terrain mesh in the payload.** The 330×331 NZTM grid ships as `tElev` (Int16 decimeters,
   row 0 = north) with placement in `meta` (`tX0`, `tY1`, `tStep` relative to the shared origin).
   The viewer builds an indexed grid mesh (~217k triangles) with a subtle elevation tint
   (`#0b0e13` → `#18202c` at 200 m), replacing the flat plane; a dark backstop plane at −2 m
   catches the horizon beyond the grid.
5. Everything else — packing scheme, shaders, bloom, controls, UI — is unchanged; the payload is a
   strict superset, and the flat pipeline files are untouched.

### Results & verification (all 17 headless checks pass)

- Building bases span **0 → 173.3 m** (mean 47.7 m); road vertices climb to 157.9 m; terrain peaks
  at **193.3 m** (Mt Eden).
- Cross-check: the tallest building (Sky Tower, 328 m) sits at base **43.7 m** — matching the
  independent landmark sample (42.2 m) from the raw DEM.
- Output: **5.61 MB** (+0.78 MB over flat: terrain grid ~146 KB raw + road elevations + base64
  overhead), still fully self-contained with zero runtime requests.
- The payoff is exactly the §3 story: the CBD now *rises from the harbour*, and the volcanic
  cones read as dark landforms under the city glow — the flat build's biggest omission for a
  city defined by its topography.

---

## 10. Decision log — iterations after the first terrain build

Everything below happened after §9's initial terrain build, in response to looking at the actual
render. Each entry records the decision, the reason, and what was rejected. Final deliverable:
`auckland-scifi-terrain.html`, **6.07 MB**, still one file, zero runtime requests.

### 10.1 Buildings as columns, not pads (supersedes §9's 6 m sink)

**Decision:** extrude every footprint as a full column from just below sea level (−2 m) up to
`ground elevation + height`; the footprint polygon is the column's clipping cross-section.
**Why:** the sunk-pad approach still risked visible gaps on steep slopes; a column *guarantees*
every building meets the terrain, with zero extra triangles (same quad count, just taller quads).
The buried portion is hidden by ordinary depth-testing against the terrain mesh.
**Kept honest:** roof stays at `base + h`, and the color ramp encodes architectural height only —
elevation is expressed by *position*, height by *color*. A hilltop cottage sits high but stays navy.

### 10.2 Height rule: trust every real tag (floor 1 m)

**Decision:** accept any tagged height > 0, flooring at 1 m; only untagged buildings get the 4 m
baseline. Previously tags ≤ 0.5 m were rejected wholesale.
**Result:** heights span 1 → 328 m; **333 buildings** with genuine sub-4 m tags (kiosks, shelters)
now render at their true size. The 1 m floor exists solely to stop zero-height plates z-fighting
the terrain.

### 10.3 Sea detection and an animated harbour

**Decision:** classify terrain cells as water where the packed elevation is *exactly* 0 — GLO-30's
sea-noise pixels (≤ 0) clamp to 0, while even beachfront land lands a few decimeters positive
after bilinear resampling. No extra data needed. **29,265 cells (26.8 % of the grid)** read as sea.
**Rendering:** deep petrol blue `#0e3552`; the terrain got a custom shader so water animates —
two slow interference swells, sparse moving glints, and the **city pulse washing across the
harbour** (same wavefront as buildings/roads, cyan-tinted). The horizon backstop plane became dark
sea blue `#081b2c` so the city reads as an isthmus in open water.
**Note:** GLO-30 has no bathymetry — the negative sea values are radar noise, not seafloor, which
is exactly why clamping is correct. Real downward relief (craters!) is above sea level and
survives: a Mt Eden transect reads rim 182 m → crater floor 152 m → rim 177 m.

### 10.4 Harbour traffic: moored boats + the Devonport ferries

**Decision:** ~155 additive glow points as boats — 110 placed on shore-adjacent water cells
(marinas hug coastlines; Westhaven emerges naturally), 45 anchored in open water, each with its own
bobbing phase. Plus **two ferries** running Devonport Wharf ↔ the downtown terminal on a 45 s
eased ping-pong, opposite phases so they cross mid-harbour — as the real ferries do.
**Implementation note:** ferry endpoints are geocoded in the *packer* (pyproj, NZTM) and shipped in
`meta.ferry` — the viewer has no projection library, so any real-world coordinate must be
quantized server-side like all other geometry.

### 10.5 Road hierarchy: ribbons for majors, lines for locals

**Problem:** the original roads export carried geometry only, and WebGL ignores `linewidth` — all
8,477 edges rendered as identical 1 px lines.
**Decision:** re-export with the OSM `highway` tag (`fetch_roads_hwy.py`, same 8,477 edges from
cache; original file untouched) and classify: **1,308 major** (motorway/trunk/primary + links),
**2,767 arterial** (secondary/tertiary), **4,402 local**. Majors render as **22 m-wide** flat
ribbon quads (1.45× glow), arterials **10 m** ribbons, locals stay 1 px lines — 21,958 ribbon
segments + 28,915 line segments. Ribbons are perpendicular-offset quads draped per-vertex on the
terrain; real width in world units is the only honest way to get thickness in WebGL.
**Payoff:** the Southern/Northwestern motorways and the radial arterials (Dominion, Sandringham,
Mt Eden Rd) now read as Auckland's actual corridor structure — the opposite of Manhattan's grid.

### 10.6 Parks painted onto terrain; trees as points

**Decision:** 3,091 OSM green-space polygons are **rasterized onto the existing 30 m terrain grid**
(`rasterio.features.rasterize`, all_touched) rather than extruded as meshes → **20,307 park cells
(~18 % of the grid)** rendered as an emerald lift in the terrain shader, breathing with the pulse.
**Why rasterize:** Auckland's parks *are* volcanoes (the Domain, Maungawhau) — a flat triangulated
polygon spanning a cone would clip through it; painting cells drapes perfectly by construction and
costs ~1 byte/cell. Rejected: earcut-extruded park polygons. Trade-off: sub-30 m pocket parks
blur — acceptable at this scale. Sea wins ties at the water's edge.
**Trees:** all **7,175** individually OSM-mapped trees as soft green glow points at
`ground + 3 m` (elevations 0–184 m — some stand on the cones). Verified present: Victoria Park,
Albert Park, Auckland Domain, Western Springs, Cornwall Park.

### 10.7 Terrain color: from invisible to neon (with a sea/park/land mask)

The terrain tint went through deliberate iterations: near-invisible slate (§9) → teal ramp →
moss green → **near-black `#061708` → neon matrix green `#2de67d` at 200 m**, tuned so only the
volcanic peaks cross the bloom threshold and softly glow. The grid now ships a 3-state mask
(`tMask`: 0 land, 1 sea, 2 park) driving three shader branches in one terrain material.

### 10.8 Zoning layer: official Unitary Plan classes on every building

**Data:** Auckland Council **Unitary Plan Base Zone** (CC-BY 4.0), 12,132 polygons fetched for the
bbox via paginated ArcGIS FeatureServer queries; the numeric `ZONE` codes decoded via the layer's
coded-value domain (57 zone types) and grouped into 7 visualization classes.
**Join:** building centroid within zone polygon (GeoPandas sjoin). Distribution: **residential
51,675 · business 7,659 · special 638 · open space 539 · other/road 391 · coastal 237 ·
industrial 89** — the low-rise blue sea vs the amber-to-cyan commercial spine, quantified.
**Rendering:** a second per-vertex Uint8 color buffer (`zcol`) built alongside the height colors,
with the same baked lambert shading; the UI toggle is a zero-cost `setAttribute` swap between the
two buffers. A legend appears only in zoning mode.

### 10.9 Power and water layers (and the Watercare lesson)

**Power (OSM):** 449 line features (394 minor_line, 54 cable, 1 line) strung **9 m overhead** with
a traveling "hum" shimmer in pale amber; **49 substations** (large glow) + 84 transformers (small)
as points. Toggleable.
**Water:** the plan was Watercare's open Water Pipe service, but their ArcGIS endpoint returns
HTTP 400 on bulk queries (true-curve geometries break `f=geojson`; both offset- and ID-pagination
die at the same features). Rather than fight it, **OSM hydrology** ships instead: **259 lines**
(122 streams, 110 pipelines, 9 rivers, 7 drains) as dim cyan flow-shimmer lines draped on the
terrain — the daylighted streams thread the valleys between the cones. Recorded upgrade path:
Watercare's downloadable shapefile, or per-feature fetch with curve densification.

### 10.10 Zoning palette: design principle discovered by iteration

The zone colors went through six rounds (chart-default → neon accents → pink business → near-white
→ light pink → cyan) before landing on the actual principle:

> **With bloom on, thematic (data) color must stay below the bloom threshold; glow is reserved
> for kinetic elements** (roads, power hum, pulse, terrain peaks). Data reads as solid matte
> volumes; energy reads as light. The two channels stop competing.

Final palette (all sub-threshold): slate other `#404960` · indigo residential `#334b9d` ·
**cyan business `#309eb6`** (echoes the scene's fresnel/scanline cyan; hue-separated from pink
roads and amber power) · crimson industrial `#ad3434` · emerald open space `#24965a` · burnt-orange
special `#b2691c` · deep-teal coastal `#1a767f`. Secondary rule: the dominant class (84 %
residential) gets the quietest accent; rare classes get the distinctive hues.

### 10.11 Robustness and attribution

- **Error surfacing:** a `window.onerror` handler prints any startup exception onto the loading
  overlay — a silent hang at "building geometry…" is now impossible to misdiagnose. (Added after a
  "demo won't open" incident whose actual cause was the OS routing `.html` to a hung browser —
  the file itself was fine, verified by executing the entire geometry pass headlessly in Node.)
- **Verification pattern:** every rebuild is checked headlessly — all script blocks compiled with
  `new Function`, the data/geometry section executed in Node with the real earcut (vertex counts
  must match exactly: 4,301,544), and payload arrays cross-checked (`sum(lens) − nLines ==
  deltaPairs` per layer).
- **Attribution footer** in the UI panel: OSM (ODbL) and Auckland Council (CC-BY 4.0) *require*
  attribution, so credits live in the artifact itself, not just this doc.

### 10.12 Files added in this phase

- `build/fetch_roads_hwy.py` → `auckland_roads_hwy.geojson` (8,477 edges + highway class)
- `build/fetch_parks.py` → `auckland_parks.geojson` (3,091), `auckland_trees.geojson` (7,175)
- `build/fetch_zoning.py` → `auckland_zoning.geojson` (12,132 Unitary Plan polygons)
- `build/fetch_power_water.py` → `auckland_power_lines/points.geojson`, plus the (unused)
  Watercare fetcher; `auckland_water_osm.geojson` (259)
- `build/pack_auckland_dem.py` / `build/template_dem.html` — extended packer + viewer
- `auckland-scifi-terrain.html` — **final: 6.07 MB**, 61,228 zoned building columns, tiered road
  web, animated harbour with ferries, parks/trees, power + water layers, 3 effect toggles +
  3 layer toggles + zoning color mode.

---

*Provenance: adapted from Milan Janosov, "One Prompt, 46,000 Buildings" —
https://milanjanosov.substack.com/p/one-prompt-46000-buildings-my-first. Data measured locally
2026-07-06/07. Sources: © OpenStreetMap contributors (ODbL); Copernicus DSM GLO-30 © ESA/Airbus
via AWS Open Data; Auckland Council Unitary Plan Base Zone (CC-BY 4.0).*


---

## 11. Phase 3 — measured heights, official networks, and a validation gate

### 11.1 LiDAR everywhere: DEM 15 m + DSM-derived building heights
- Terrain moved from Copernicus GLO-30 (30 m DSM) to the **Auckland Council
  2024 LiDAR DEM** (bare earth, 1 m native). The service is TilesOnly, so
  `build/fetch_dem_2024.py` mosaics its LERC2D tiles at LOD 6 (8 m) and the
  pack resamples (average) onto a 15 m NZTM grid (658×661). Hillshade +
  20/100 m shader contours make the relief legible from any distance.
- **The central §4 problem — 97% of buildings without height — is now solved
  by derivation**: `build/fetch_dsm_2024.py` pulls the companion 2024 **DSM**
  (top surface) at LOD 8 (2 m, 380 tiles); the pack rasterizes footprints onto
  the DSM grid (interior pixels only) and sets height = median DSM − centroid
  DEM ground, accepted in 2–350 m. Result: **56,005 of 61,228 buildings
  snapped to measured heights** (median 4.7 m, p95 9.0 m); OSM-tagged heights
  (319 + 1,475) are kept untouched; 3,429 sub-pixel footprints keep the 4 m
  default. Provenance code per building: 0 default / 1 height / 2 levels /
  3 LiDAR.

### 11.2 Official datasets replace OSM where the authority publishes better
- Zoning: full-region operative Unitary Plan download (139,417 polygons),
  bbox-filtered; official ZONE code domain embedded (hover tooltips show the
  exact operative zone).
- Rail: AT `Train_Route` service patterns (81 in bbox → deduped to 5 corridor
  lines: EAST/STH/ONE/WEST + Te Huia).
- Bus: AT `BusService` patterns (241 in bbox, 80 route numbers), multiplicity
  kept so additive rendering shows service density.
- Wastewater: Watercare pipe network (26,285 mains in bbox from the 531,818
  regional file). Tsunami evacuation zones from Auckland Emergency Management.
- All raw data reorganized under `datasets/`; regional files are hard-clipped
  to the study area (a validator catch: OSM ferry ways ran to Waiheke).

### 11.3 Validation gate
`build/validate.py` decodes the payload back out of the built HTML and runs
51 checks: structural consistency of all ten packed line families, ground
truths (Maungawhau 196 m, harbour 0 m, Sky Tower 328 m, DSM max = Sky Tower
mast), CRL length vs the real twin 3.45 km tunnels and station-to-alignment
distances, semantic checks on AT modes and zone-code names, extent clipping,
an independent buffer-method recomputation of the 35%/6% corridor statistic,
and the solar model's sunrise vs the almanac. Run after every pack.

### 11.4 Presentation phase (viewer)
Cinematic tour (19 chapters, official-source captions), in-page video
recording (up to true 4K with soundtrack), day/night solar cycle with a real
Matariki sky, GPU-picked hover tooltips, upzoning highlight with the corridor
evidence, focus-dim for network layers, collapsible mono-typeface panel,
north arrow/scale bar, and a sources-and-methods modal. Detailed provenance
tables live in SOURCES.md.
