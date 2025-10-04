# Sentinel‑2 Grid Explorer — Streamlit

A lightweight Streamlit version of a Sentinel‑2 tile grid explorer (inspired by DPIRD's Leaflet app).

## Features
- Interactive map (Leaflet via `streamlit-folium`).
- Search tiles by MGRS tile name (e.g., `43PDN,43PDQ`).
- Draw a rectangle to select tiles by area.
- Export your selection to **GeoJSON** and **CSV**.
- Basemap toggle: OpenStreetMap / Esri Satellite.
- Works entirely client-side except the initial GeoJSON download.

## Data sources
- **Default**: GeoJSON from the community project `bencevans/sentinel-2-grid` via UNPKG CDN.  
  URL: `https://unpkg.com/sentinel-2-grid/data/grid.json`
- **Alternate**: Zenodo GeoJSON (~21 MB): DOI 10.5281/zenodo.10998972

> Note: These community datasets include properties like `name` (tile id) and `epsg`.
> The app computes tile bounding boxes from polygon coordinates for fast viewport filtering.

## Quickstart (local)
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Usage
1. Choose the grid data source in the sidebar (or upload your own GeoJSON).
2. Search by tile IDs (comma-separated or partial, e.g., `43P`).
3. Draw a rectangle on the map to subset tiles.
4. Download GeoJSON/CSV of the selection.

## Notes
- Selection uses **bbox intersection** for speed (sufficient for tile grids).
- If you need precise geometry ops, you can extend this with `shapely`/`geopandas`.
- If the UNPKG source is slow in your region, switch to the Zenodo source or upload a local copy.