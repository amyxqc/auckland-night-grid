# Data Provenance — Auckland // Night Grid

Study area: 174.72–174.82°E, 36.90–36.82°S (central Tāmaki Makaurau).
All data fetched 6–7 July 2026. Built output: `auckland-scifi-terrain.html`
(single self-contained file; all data embedded as base64 typed arrays).

**Pipeline**: fetch scripts → raw files in repo root (GeoJSON / GeoTIFF) →
`build/pack_auckland_dem.py` (reproject → quantize → delta-encode → base64)
→ injected into `build/template_dem.html` at the `/*PAYLOAD*/` marker.

---

## Table A — Acquisition

| # | Dataset | Publisher | Access method | Format received | Fetch script | Raw file | License |
|---|---|---|---|---|---|---|---|
| 1 | Building footprints | OpenStreetMap contributors | OSMnx (Overpass under the hood), bbox query | GeoJSON, EPSG:4326 | (pre-existing export) | `auckland_buildings.geojson` (27.6 MB, 61,228 feats) | ODbL |
| 2 | Road network + classification | OpenStreetMap | OSMnx `graph_from_bbox(network_type="drive")` → edges GDF | GeoJSON, EPSG:4326 | `build/fetch_roads_hwy.py` | `auckland_roads_hwy.geojson` | ODbL |
| 3 | Terrain DEM 2024 (LiDAR bare-earth, 1 m) | Auckland Council | ArcGIS tiled ImageServer, REST `/tile/{lod}/{row}/{col}` (exportImage disabled: TilesOnly) | LERC2D binary tiles, LOD 6 (8 m), 30 tiles | `build/fetch_dem_2024.py` | `auckland_dem_2024.tif` (GeoTIFF, EPSG:2193) | CC-BY 4.0 |
| 3b | Surface DSM 2024 (LiDAR top-of-surface, 1 m) | Auckland Council | same tile scheme, `Auckland_DSM_2024/ImageServer` | LERC2D tiles, LOD 8 (2 m), 380 tiles | `build/fetch_dsm_2024.py` | `auckland_dsm_2024.tif` | CC-BY 4.0 |
| 4 | Unitary Plan base zones | Auckland Council | (a) FeatureServer paginated GeoJSON envelope query; (b) superseded by user's full-region portal download | GeoJSON, EPSG:4326 | `build/fetch_zoning.py` (a) | (b) `Unitary_Plan_Base_Zone_-2359022460831976222.geojson` (312 MB, 139,417 feats) | CC-BY 4.0 |
| 5 | ZONE code → official name domain | Auckland Council | FeatureServer layer metadata `?f=pjson`, `fields[].domain.codedValues` | JSON | one-off query; embedded as `ZONE_NAMES` dict in pack script | — | CC-BY 4.0 |
| 6 | Tsunami evacuation zones | Auckland Emergency Management via council portal | Manual portal download | GeoJSON, EPSG:4326 (2 multipolygons: Red, Yellow) | — | `Tsunami_Evacuation_Zone_7560488303546174784.geojson` | CC-BY 4.0 |
| 7 | Power lines & points | OpenStreetMap | OSMnx features (power=line/substation/transformer) | GeoJSON, EPSG:4326 | `build/fetch_power_water.py` | `auckland_power_lines/points.geojson` | ODbL |
| 8 | Streams / drains / pipelines | OpenStreetMap | OSMnx features (waterway tags) | GeoJSON, EPSG:4326 | `build/fetch_power_water.py` | `auckland_water_osm.geojson` | ODbL |
| 9 | Parks — **Park Extents** (name, local board, address per park) | **Auckland Council** | Manual portal download (3,944 regional records; 266 in study area) | GeoJSON, EPSG:4326 | — | `datasets/Park_Extents_-2540698116271247425.geojson` | CC-BY 4.0 |
| 10 | Street & park trees | OpenStreetMap | OSMnx features (natural=tree) | GeoJSON points, EPSG:4326 | `build/fetch_parks.py` | `auckland_trees.geojson` (7,175 pts) | ODbL |
| 11 | Rail lines | OpenStreetMap | OSMnx `features_from_bbox({railway: rail/light_rail/subway})` | GeoJSON, EPSG:4326 | `build/fetch_transit.py` | `auckland_rail.geojson` (249 lines) | ODbL |
| 12 | Ferry routes | OpenStreetMap | OSMnx `features_from_bbox({route: ferry})` | GeoJSON, EPSG:4326 | `build/fetch_transit.py` | `auckland_ferry_routes.geojson` (42 lines) | ODbL |
| 13 | Superseded: OSM cycleways (replaced by #21) | OpenStreetMap | OSMnx `features_from_bbox({highway: cycleway})` | GeoJSON, EPSG:4326 | `build/fetch_transit.py` | `auckland_cycleways.geojson` (950 lines) | ODbL |
| 14 | City Rail Link alignment | OpenStreetMap | OSMnx rail/subway query, filtered `tunnel=yes` + name contains "City Rail Link" | GeoJSON, EPSG:4326 | `build/fetch_recent_transit.py` | `auckland_crl.geojson` (10 ways) | ODbL |
| 15 | Bus route network | **Auckland Transport** via Auckland Open Data | Manual portal download (532 service patterns, ROUTENUMBER/ROUTENAME/MODE) | GeoJSON, EPSG:4326 (+ companion CSV attribute table) | — | `datasets/BusService_busroutes.geojson` | CC-BY 4.0 |
| 16 | Train routes | **Auckland Transport** via Auckland Open Data | Manual portal download (97 service patterns) | GeoJSON, EPSG:4326 | — | `datasets/Train_Route.geojson` | CC-BY 4.0 |
| 17 | Wastewater pipe network | **Watercare** via open data | Manual portal download (531,818 pipes region-wide; FAC_DESC, MATERIAL, INSTALLED, invert levels) | GeoJSON, EPSG:4326 | — | `datasets/Wastewater_Pipe.geojson` (581 MB) | CC-BY 4.0 |
| 21 | Cycling Network (facility type/status/local board) | **Auckland Transport** via Auckland Open Data | Manual portal download (ROADNAME, TYPEOFFACILITY, STATUS, LOCALBOARD; 292 facilities in study area) | GeoJSON, EPSG:4326 | — | `datasets/Cycling_Network.geojson` | CC-BY 4.0 |
| 22 | Train stations | **Auckland Transport** via Auckland Open Data | Manual portal download (platform-level stops; 90 in study area → 11 stations) | GeoJSON points, EPSG:4326 | — | `datasets/Train_Station.geojson` | CC-BY 4.0 |
| 23 | School bus routes | **Auckland Transport** via Auckland Open Data | Manual portal download (489 records region-wide) | GeoJSON, EPSG:4326 | — | `datasets/BusService_schoolbusroutes.geojson` | CC-BY 4.0 |
| 24 | Bus stops / school bus stops | **Auckland Transport** via Auckland Open Data | Manual portal downloads (STOPNAME + stop CODE; 726 / 25 in study area) | GeoJSON points, EPSG:4326 | — | `datasets/BusService_-busstops.geojson`, `BusService_schoolbusstops.geojson` | CC-BY 4.0 |
| 25 | Population grid 250 m (ERP, PopEst2022–2025) — **staged, currently disabled** (`POP_ENABLED` flag in the pack script) | **Stats NZ** Datafinder (layer 119709) | Manual portal export (SHP; `build/fetch_population.py` documents the keyed WFS/API route) | Shapefile, EPSG:2193 (6,926 Auckland cells) | `build/fetch_population.py` (alt.) | `datasets/statsnz-new-zealand-estimated-resident-population-grid-250-metre-SHP/` | CC-BY 4.0 |
| 18 | Superseded: OSM bus relations | OpenStreetMap | Raw Overpass POST `rel["route"="bus"]` (replaced by #15) | Overpass JSON | `build/fetch_recent_transit.py` | `datasets/auckland_bus.geojson` | ODbL |
| 19a | Superseded: OSM parks (replaced by #9) | OpenStreetMap | OSMnx features (leisure/landuse) | GeoJSON | `build/fetch_parks.py` | `datasets/auckland_parks.geojson` | ODbL |
| 19 | Superseded: OSM rail lines | OpenStreetMap | OSMnx (replaced by #16 for the rail layer) | GeoJSON | `build/fetch_transit.py` | `datasets/auckland_rail.geojson` | ODbL |
| 20 | Superseded: Copernicus GLO-30 DSM | ESA/Airbus | (earlier builds only, replaced by #3) | GeoTIFF | `build/fetch_dem.py` | `datasets/auckland_dem.tif` | Copernicus terms |

All raw data now lives under `datasets/`; fetch scripts and the pack script
point there.

### Portals & endpoints (where to get each dataset)

- **OpenStreetMap** (#1, 2, 7, 8, 10–14, 18, 19, 19a) — fetched with
  [OSMnx](https://osmnx.readthedocs.io) over the
  [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API)
  ([overpass-api.de](https://overpass-api.de/api/interpreter), fallback
  [overpass.kumi.systems](https://overpass.kumi.systems/api/interpreter));
  © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
- **Auckland Council Open Data** (#3, 3b, 4, 5, 6, 9) —
  [data-aucklandcouncil.opendata.arcgis.com](https://data-aucklandcouncil.opendata.arcgis.com)
  (also browsable via [GeoMaps](https://geomapspublic.aucklandcouncil.govt.nz)).
  Direct dataset pages:
  [DEM 1 m 2024](https://data-aucklandcouncil.opendata.arcgis.com/content/aucklandcouncil::auckland-region-digital-elevation-model-dem-1m-2024) (#3) ·
  [DSM 2024](https://data-aucklandcouncil.opendata.arcgis.com/content/aucklandcouncil::auckland-region-digital-surface-model-dsm-2024) (#3b) ·
  [Unitary Plan Base Zone](https://data-aucklandcouncil.opendata.arcgis.com/datasets/aucklandcouncil::unitary-plan-base-zone) (#4, 5) ·
  [Tsunami Evacuation Zone](https://data-aucklandcouncil.opendata.arcgis.com/datasets/aucklandcouncil::tsunami-evacuation-zone) (#6) ·
  [Park Extents](https://data-aucklandcouncil.opendata.arcgis.com/datasets/aucklandcouncil::park-extents) (#9).
  The DEM/DSM were fetched from the council's ArcGIS tiled ImageServers under
  `tiledimageservices1.arcgis.com/n4yPwebTjJCmXB6W/…`; zoning from the
  `Unitary_Plan_Base_Zone` FeatureServer under
  `services1.arcgis.com/n4yPwebTjJCmXB6W/…` — exact endpoints are in
  `build/fetch_dem_2024.py`, `build/fetch_dsm_2024.py`, `build/fetch_zoning.py`.
- **Auckland Transport GIS Open Data** (#15, 16, 21, 22, 23, 24) —
  [data-atgis.opendata.arcgis.com](https://data-atgis.opendata.arcgis.com).
  Direct dataset pages:
  [BusService (map service the `BusService_*` exports came from)](https://data-atgis.opendata.arcgis.com/maps/ATgis::busservice) ·
  [Bus Route](https://data-atgis.opendata.arcgis.com/datasets/ATgis::bus-route) /
  [Bus Stop](https://data-atgis.opendata.arcgis.com/datasets/ATgis::bus-stop) (#15, 24) ·
  [School Bus Route](https://data-atgis.opendata.arcgis.com/datasets/ATgis::school-bus-route) /
  [School Bus Stop](https://data-atgis.opendata.arcgis.com/datasets/ATgis::school-bus-stop) (#23, 24) ·
  [Train Route](https://data-atgis.opendata.arcgis.com/datasets/ATgis::train-route) (#16) ·
  [Train Station](https://data-atgis.opendata.arcgis.com/datasets/ATgis::train-station) (#22) ·
  [Cycle Facility Network](https://data-atgis.opendata.arcgis.com/datasets/ATgis::cycle-facility-network)
  (#21; our July 2026 download was titled "Cycling Network" — this is the
  matching layer the hub lists today).
- **Watercare Open Data** (#17) —
  [data-watercare.opendata.arcgis.com](https://data-watercare.opendata.arcgis.com) ·
  [Wastewater Pipe](https://data-watercare.opendata.arcgis.com/datasets/Watercare::wastewater-pipe).
- **Stats NZ Datafinder** (#25) —
  [layer 119709: NZ Estimated Resident Population Grid 250 m](https://datafinder.stats.govt.nz/layer/119709)
  (free account needed for export / API key).
- **Copernicus GLO-30 DSM** (#20, superseded) — public AWS mirror
  [copernicus-dem-30m.s3.amazonaws.com](https://copernicus-dem-30m.s3.amazonaws.com/),
  via the [Copernicus Data Space](https://dataspace.copernicus.eu/).

Non-file inputs hardcoded from reference values: CRL station coordinates
(4 lon/lat pairs), Devonport↔downtown ferry endpoints, M45 star catalogue
positions (J2000), galactic plane parameters, solar declination for early July.

## Table B — Extraction & transformation

| # | Dataset | What was extracted | Transformations applied (in `pack_auckland_dem.py` unless noted) |
|---|---|---|---|
| 1 | Buildings | polygons; `height`, `building:levels`, `name` tags | reproject 4326→2193 (NZTM); polygon orientation normalized (CCW exterior); rings quantized to **decimeters** relative to bbox origin; long jumps midpoint-subdivided until deltas fit int16; **height hierarchy**: OSM `height` tag (319) → `levels`×3.2 m (1,475) → **LiDAR DSM−ground** (56,005: median 2 m DSM sample inside the footprint, interior pixels only, minus centroid DEM base; accepted if 2–350 m) → 4 m default (3,429, footprints too small for an interior pixel); provenance flag per building (0 default / 1 height / 2 levels / 3 LiDAR); zone code via centroid-within join to #4; names as sparse `[index, name]` list |
| 2 | Roads | polylines; `highway` tag | reproject → quantize → subdivide as above; tier classification: motorway/trunk/primary(+links)=2, secondary/tertiary=1, else 0; per-vertex elevation sampled from DEM (decimeter int16) |
| 3 | DEM | 30 LERC tiles, F32 elevations | LERC-decoded (`lerc` py pkg), mosaicked, written as 8 m GeoTIFF (fetch script); pack: `rasterio.reproject` with **average** resampling onto a regular north-up 15 m NZTM grid (658×661), clamped ≥0 (sea), rounded to decimeter int16 |
| 4 | Zoning | `ZONE` int code + geometry | bbox-filtered read (pyogrio) of the full-region file; reproject; **centroid-within spatial join** buildings→zones; two per-building outputs: raw ZONE code (uint8) + 7-class visual rollup; class map maintained by hand from the code domain |
| 5 | Zone domain | 56 code→name pairs | filtered to the ~30 codes present in bbox; embedded in payload meta |
| 6 | Tsunami | `ZONETYPE` (Red/Yellow) + multipolygons | reproject; rasterized per severity onto the same 15 m grid (`all_touched`), cell value = max severity (0 none / 1 yellow / 2 orange / 3 red); result: 67,683 red + 9,764 yellow cells |
| 7 | Power | line geometry; point `power` tag | packed polylines + per-vertex DEM elevation; points quantized with elevation; substation flag (uint8) |
| 9 | Parks (council) | polygons + DESCRIPTION/SITE/LOCALBOARD/STREET*/CITY | bbox read + clip; rasterized to grid mask value 2 (terrain tint) AND packed as quantized polygon rings with an attribute table (`meta.parkInfo`, SITEDESCRIPTION dropped as redundant) for hover tooltips via an invisible draped pick surface |
| 8, 10, 12 | Water / trees / ferry | geometry only | packed polylines + per-vertex DEM elevation; trees: quantized points + sampled elevation |
| 21 | Cycling Network (AT) | lines + ROADNAME / TYPEOFFACILITY / STATUS / LOCALBOARD | bbox read + clip; packed polylines with a per-line attribute index into `meta.cycleInfo` (hover tooltip) |
| 22 | Train stations (AT) | platform stop points + STOPNAME | platform names ("X Train Station 2") collapsed by regex to one point per station (mean of platforms, 90 → 11); merged with the 4 CRL stations (150 m dedupe, CRL macron names win) → `meta.stations` |
| 23 | School bus routes (AT) | route-pattern lines + ROUTENUMBER/ROUTENAME | bbox read + clip; packed with attribute table `meta.schoolRoutes` |
| 24 | Bus / school stops (AT) | STOPNAME + CODE points | quantized points + DEM elevation; names packed as "STOPNAME · stop CODE" in `meta.busStops` / `meta.schoolStops` |
| 25 | Population (Stats NZ) | PopEst2025 + PopEst2022 per cell; original CENTROID_X/Y | cells intersecting the study box indexed onto a 250 m NZTM lattice **by original cell centroid** (coastal cells are shoreline-clipped, so bounds are unreliable); fractional ERP values rounded to whole people; two uint16 grids (2025 + 2022) + lattice placement in `meta.pop` |
| 14 | CRL | tunnel ways (name-filtered) | packed polylines + elevation; 4 station lon/lat → NZTM → quantized, with DEM-sampled ground elevation, into `meta.crlStations` |
| 15 | Bus (AT BusService) | route-pattern lines + ROUTENUMBER | bbox-filtered read + hard shapely clip (regional routes run far outside the extent); **multiplicity across 532 patterns deliberately preserved** so overlaps encode service density; reproject; packed |
| 16 | Train (AT Train_Route) | route-pattern lines + ROUTENUMBER | bbox read + clip; **deduplicated to one line per route number** so overlapping patterns don't overdraw the corridor; per-vertex DEM elevation |
| 17 | Wastewater (Watercare) | pipe lines + FAC_DESC | bbox read + clip of the 531,818-pipe regional file; laterals dropped via FAC_DESC filter to keep the mains; per-vertex DEM elevation |
| — | Corridor stats | derived | `sjoin_nearest` from 61,228 building centroids to tier≥1 roads → distance; crossed with intensification-zone flag (codes 8/60/71); shares at ≤150 m vs ≥300 m embedded in `meta.corridorStats` |

## Table C — Payload encoding & model integration

| # | Dataset | Payload keys (all base64 typed arrays) | How it appears in the model |
|---|---|---|---|
| 1 | Buildings | `bLens/bRoles`(u16/u8) `bStarts`(i32) `bDeltas`(i16) `bRings`(u8) `bHeights/bBase`(f32) `bZone/bZoneCode/bHSrc`(u8), `meta.names` | one merged mesh: walls extruded sea-level→base+height, roofs earcut-triangulated; vertex colors ×2 (height ramp / per-code zoning palette); per-vertex building ID (GPU picking → hover tooltip), intensification flag (violet highlight mode); fresnel/scanline/pulse shader |
| 2 | Roads | `rLens/rStarts/rDeltas/rElev/rTier` | tier 0 → 1 px line segments; tiers 1–2 → 10/22 m glow ribbons draped on terrain, city-pulse shader; polylines re-used as arc-length-parameterized routes for the animated car fleet (headlight/taillight points, binary-search position updates); tier≥1 lines are the corridor-evidence reference |
| 3 | DEM | `tElev`(i16 dm) `tMask`(u8) + grid placement in meta | indexed 658×661 terrain mesh; elevation ramp colors, computed normals → NW hillshade, `fwidth`-antialiased 20/100 m contour lines, sea (elev 0) animated water shader, park cells emerald; every other layer's elevation source |
| 4/5 | Zoning | `bZone/bZoneCode`, `meta.zoneNames` | detailed per-code palette (Mixed Use magenta vs Single House indigo etc.); data-driven legend with counts; official zone name in hover tooltip; intensification flag |
| 6 | Tsunami | `tTsu`(u8) | terrain-shader overlay: severity-colored breathing wash (red/orange/yellow), checkbox layer |
| 7 | Power | `pwLens/…/pwElev`, `pwPtXY/pwPtE/pwPtT` | amber overhead lines (+9 m) with traveling hum; substation/transformer glow points |
| 8 | Water | `waLens/…/waElev` | cyan flow-shimmer lines |
| 9 | Parks | folded into `tMask` (=2) | emerald lift in terrain shader, breathing with pulse |
| 10 | Trees | `vTreeXY/vTreeE` | soft green glow points |
| 11 | Rail | `rlLens/…/rlElev` | violet shimmer lines + 3-dot train chains animated along arc-length routes |
| 12 | Ferry routes | `feLens/…/feElev` | cyan marching-dash sea lanes (+ the 2 animated Devonport ferries from `meta.ferry`) |
| 21 | Cycling Network | `cyLens/…/cyElev`, `cyAttr`, `meta.cycleInfo` | thin green lines (off by default); hover shows facility type, status, road & local board |
| 22 | Train stations | `meta.stations` | glow points + name-label sprites + hover discs, part of the rail layer |
| 23 | School bus | `sbLens/…/sbElev`, `sbAttr`, `meta.schoolRoutes` | school-bus-yellow marching dashes, sharing the bus-routes toggle |
| 24 | Stops | `bsXY/bsE`, `sbsXY/sbsE` | coral / yellow dots synced with the bus layer; hover shows stop name & code |
| 25 | Population | `tPop`, `tPop22` (u16 grids), `meta.pop` | 250 m data texture sampled in the terrain shader — blue→hot-pink heat wash on land (off by default) with in-frame totals in the legend; building tooltips add "~N residents in this 250 m cell" |
| 14 | CRL | `crLens/…/crElev`, `meta.crlStations` | x-ray alignment (+6 m) with traveling bright pulses; 240 m beacon shafts at the four stations |
| 15 | Bus | `buLens/…/buElev` | additive coral lines at α=0.055 — overlapping AT service patterns sum, so frequent corridors glow (service-density heat map by construction) |
| 16 | Train | `rlLens/…/rlElev` | violet shimmer lines (official AT corridors) + 3-dot train chains animated along arc-length routes |
| 17 | Wastewater | `wwLens/…/wwElev` | dim copper x-ray lines with a slow down-network flow shimmer; "Wastewater mains" checkbox (off by default) |
| — | Corridor stats | `meta.corridorStats` | quoted live in the tour's upzoning caption (35% vs 6%) |

Encoding conventions: all coordinates are decimeter integers relative to the
building-bbox origin; polylines/rings stored as first-vertex (i32) + per-vertex
deltas (i16); elevations decimeter i16; everything base64-encoded and decoded
in the browser into typed arrays with zero parsing.

---

## Method caveats

- **"Intensification zones" is inferred from the current plan, not a
  before/after diff**: it flags today's zone *types* created to enable density
  (THAB 8, Mixed Housing Urban 60, Two-Storey Medium Density 71). No legacy
  district-plan layer was compared parcel-by-parcel; the 35%/6% corridor
  figures are a spatial correlation in the operative plan.
- Heights: 319 OSM `height` tags and 1,475 `building:levels` are kept as-is;
  **56,005 heights are LiDAR-derived** (median 2024 DSM sample inside each
  footprint minus DEM ground at the centroid, accepted within 2–350 m); the
  remaining 3,429 footprints are too small for an interior 2 m DSM pixel and
  keep the 4 m default. DSM limits: overhanging canopy can inflate small
  structures; medians sit below parapets. Provenance is flagged per building
  in the hover tooltip.
- Bus-route glow sums overlapping AT service patterns (532 in the study
  area) — a service-density proxy, not timetable frequency.
- **Power is indicative, not authoritative**: the layer draws what OSM
  volunteers have mapped (449 ways, mostly overhead 11 kV, + 133
  substations/transformers). Central Auckland's distribution network
  (Vector) is largely underground and its geometry is not open data; the
  only national-grid asset in the window is Transpower's 220 kV Hobson St
  cable (2 features in Transpower's open FeatureServer, CC-BY 4.0). The
  panel labels the layer "Power lines — OSM · partial".
- Building zone assignment is centroid-based; parcels straddling zone
  boundaries take the zone under their centroid.
- **Population figures are estimates, not official statistics** (Stats NZ's
  own framing): SA1 estimated resident population, rounded to the nearest 10,
  is proportionally spread over dwelling point locations (Statistical
  Location Register) and summed per 250 m cell. PopEst2025/2024 are
  provisional (published Oct 2025, based on the 2023 Census); year-on-year
  cell changes can also reflect SA1 boundary and dwelling-dataset revisions
  rather than real population change. Cell values are fractional after the
  spread; we round to whole people at pack time.

## Narrative sources (tour captions)

- Wynyard Quarter / Te Ara Tukutuku: [Eke Panuku](https://www.panuku.co.nz/wynyard-quarter) ·
  [Wynyard Point chapter](https://www.ekepanuku.co.nz/wynyard-quarter/chapter/wynyard-point) ·
  [OurAuckland 2022](https://ourauckland.aucklandcouncil.govt.nz/news/2022/03/the-plan-for-the-next-stage-of-wynyard-quarter/) ·
  [NZ Herald](https://www.nzherald.co.nz/property/wynyard-quarter-park-taking-shape-as-te-ara-tukutuku-earthworks-progress/GN3MFULSJBAPRELTPYPBIRJSXI/)
- AT frequent bus network (42 routes, ≥every 15 min, 7am–7pm, 7 days;
  ~750k residents within a 10-min walk):
  [AT — frequent buses on key routes](https://at.govt.nz/bus-train-ferry/bus-services/frequent-buses-on-key-routes)
- Watercare wastewater network (8,000+ km of pipes, 518 pump stations,
  400M litres/day): [Watercare — wastewater](https://www.watercare.co.nz/home/about-us/what-we-do/wastewater)
- City Rail Link (handover June 2026, opening H2 2026):
  [cityraillink.co.nz](https://www.cityraillink.co.nz/) ·
  [Auckland Transport](https://at.govt.nz/projects-initiatives/city-centre-projects-and-initiatives/city-rail-link-auckland-s-new-network-in-2026) ·
  [1News](https://www.1news.co.nz/2025/11/28/aucklands-long-awaited-city-rail-link-to-open-in-second-half-of-2026/)

## Software

[three.js](https://threejs.org) r147 (MIT) ·
[earcut](https://github.com/mapbox/earcut) 2.2.4 (ISC) ·
[GeoPandas](https://geopandas.org) /
[pyogrio](https://pyogrio.readthedocs.io) /
[rasterio](https://rasterio.readthedocs.io) /
[pyproj](https://pyproj4.github.io/pyproj) /
[OSMnx](https://osmnx.readthedocs.io) /
[NumPy](https://numpy.org) /
[lerc](https://github.com/Esri/lerc) (Apache-2.0) ·
[ffmpeg](https://ffmpeg.org) (video conversion) ·
WebAudio original generative score (no licensed audio bundled)
