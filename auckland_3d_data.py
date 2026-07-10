import osmnx as ox

# Get building footprints for Auckland, New Zealand
buildings = ox.features_from_place("Auckland Central, Auckland, New Zealand", tags={"building": True})
buildings = buildings[buildings.geometry.type.isin(["Polygon", "MultiPolygon"])]
cols = [c for c in ["height", "building:levels", "name"] if c in buildings.columns]
buildings = buildings[cols + ["geometry"]].reset_index(drop=True)
buildings.to_file("auckland_buildings.geojson", driver="GeoJSON")
print(f"✓ Saved {len(buildings)} building footprints")             
