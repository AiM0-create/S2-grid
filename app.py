import json
import io
import math
import requests
import streamlit as st
from streamlit_folium import st_folium
import folium
from folium.plugins import Draw

st.set_page_config(page_title="Sentinel‑2 Grid Explorer (Streamlit)", layout="wide")

# -------------------------
# Constants / Data sources
# -------------------------
DEFAULT_GEOJSON_URL = "https://unpkg.com/sentinel-2-grid/data/grid.json"  # bencevans/sentinel-2-grid
ALT_ZENODO_URL = "https://zenodo.org/records/10998972/files/sentinel2_tiling_grid_wgs84.geojson?download=1"  # ~21MB

# -------------------------
# Helpers
# -------------------------
@st.cache_data(show_spinner=False)
def fetch_geojson(url: str) -> dict:
    """Download GeoJSON from URL and return as a dict."""
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.json()

def feature_bbox(coords):
    """Compute bbox [minx, miny, maxx, maxy] from Polygon/MultiPolygon coords in lon/lat."""
    # coords may be Polygon: [rings], MultiPolygon: [[rings], [rings], ...]
    def update_bbox(b, x, y):
        b[0] = min(b[0], x)
        b[1] = min(b[1], y)
        b[2] = max(b[2], x)
        b[3] = max(b[3], y)
    bbox = [math.inf, math.inf, -math.inf, -math.inf]
    if isinstance(coords[0][0][0], (int, float)):  # Polygon -> coords[ring][i][xy]
        for ring in coords:
            for x, y in ring:
                update_bbox(bbox, x, y)
    else:  # MultiPolygon -> coords[poly][ring][i][xy]
        for poly in coords:
            for ring in poly:
                for x, y in ring:
                    update_bbox(bbox, x, y)
    return bbox

def add_bboxes(geojson: dict):
    for feat in geojson.get("features", []):
        geom = feat.get("geometry", {})
        if not geom:
            continue
        try:
            if "bbox" not in feat:
                feat["bbox"] = feature_bbox(geom["coordinates"])
        except Exception:
            # ignore features that fail bbox calc
            pass

def filter_by_name(features, query):
    query = query.strip().upper()
    if not query:
        return list(features)
    # support comma-separated terms
    terms = [t.strip() for t in query.split(",") if t.strip()]
    out = []
    for f in features:
        name = str(f.get("properties", {}).get("name") or f.get("properties", {}).get("id") or "").upper()
        if any(t in name for t in terms):
            out.append(f)
    return out

def filter_by_bbox(features, bbox):
    """Return features whose bbox intersects provided bbox [minx, miny, maxx, maxy]."""
    if not bbox:
        return list(features)
    minx, miny, maxx, maxy = bbox
    out = []
    for f in features:
        fb = f.get("bbox")
        if not fb:
            continue
        fminx, fminy, fmaxx, fmaxy = fb
        # bbox intersection test
        if not (fmaxx < minx or fminx > maxx or fmaxy < miny or fminy > maxy):
            out.append(f)
    return out

def to_geojson(features):
    return {"type": "FeatureCollection", "features": features}

def to_csv_rows(features):
    rows = []
    for f in features:
        props = f.get("properties", {})
        name = props.get("name") or props.get("id") or ""
        epsg = props.get("epsg", "")
        # Also include simple bbox columns
        bb = f.get("bbox") or [None, None, None, None]
        rows.append({
            "name": name,
            "epsg": epsg,
            "minx": bb[0], "miny": bb[1], "maxx": bb[2], "maxy": bb[3]
        })
    return rows

def styled_geojson_layer(features, color_by_zone=True):
    """Create a Folium GeoJson with light styling; color differences by UTM zone if possible."""
    def style_function(feat):
        props = feat.get("properties", {})
        name = str(props.get("name") or props.get("id") or "")
        # First 2 digits are UTM zone (sometimes 1-2 digits). Extract leading digits.
        zone_digits = "".join([c for c in name if c.isdigit()])
        try:
            zone = int(zone_digits[:2]) if len(zone_digits) >= 2 else (int(zone_digits[:1]) if zone_digits else 0)
        except Exception:
            zone = 0
        # color hash (repeatable palette)
        palette = [
            "#1f77b4","#ff7f0e","#2ca02c","#d62728","#9467bd",
            "#8c564b","#e377c2","#7f7f7f","#bcbd22","#17becf"
        ]
        color = palette[zone % len(palette)] if color_by_zone else "#3388ff"
        return {"weight": 1, "color": color, "fillOpacity": 0.05}
    gj = folium.GeoJson(
        data=to_geojson(features),
        name="Sentinel‑2 tiles",
        style_function=style_function,
        tooltip=folium.GeoJsonTooltip(fields=["name", "epsg"], aliases=["Tile", "EPSG"], sticky=False)
    )
    return gj

# -------------------------
# UI
# -------------------------
with st.sidebar:
    st.title("🛰️ Sentinel‑2 Grid Explorer")
    st.caption("Streamlit port inspired by DPIRD's Leaflet app; grid from community datasets.")
    data_src = st.selectbox(
        "Grid data source",
        ["UNPKG (GeoJSON, full)", "Zenodo (GeoJSON, full)", "Upload your own GeoJSON"],
        help="UNPKG is ~few MB but many features; Zenodo is ~21MB. Upload lets you use a custom subset."
    )
    url = DEFAULT_GEOJSON_URL if data_src.startswith("UNPKG") else ALT_ZENODO_URL
    uploaded = None
    if data_src == "Upload your own GeoJSON":
        uploaded = st.file_uploader("GeoJSON file", type=["geojson","json"])

    query = st.text_input("Search tiles (comma‑separated, e.g. 43PDN,43PDQ)")

    st.markdown("---")
    st.subheader("Selection")
    st.write("Use the rectangle tool on the map to select by bounding box. Combine with search to narrow down.")

    st.markdown("---")
    basemap = st.radio("Basemap", ["OpenStreetMap", "Esri Satellite"], horizontal=True)

# Load data
with st.spinner("Loading grid…"):
    if uploaded:
        geojson = json.load(uploaded)
    else:
        geojson = fetch_geojson(url)
    add_bboxes(geojson)
    features_all = geojson.get("features", [])
    # Some datasets use 'id' rather than 'name' – ensure both exist
    for f in features_all:
        props = f.setdefault("properties", {})
        if not props.get("name") and props.get("id"):
            props["name"] = props["id"]

# Filter by text
features_text = filter_by_name(features_all, query)

# Map
col_map, col_table = st.columns([2,1], gap="large")
with col_map:
    m = folium.Map(location=[20.59, 78.96], zoom_start=4, tiles="OpenStreetMap")
    if basemap == "Esri Satellite":
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{x}/{y}",
            attr="Tiles © Esri"
        ).add_to(m)

    # Drawing controls for bbox selection
    draw = Draw(
        draw_options={
            "polyline": False, "polygon": False, "circle": False, "marker": False, "circlemarker": False,
            "rectangle": {"shapeOptions": {"color": "#ff7800", "weight": 1}}
        },
        edit_options={"edit": False, "remove": True}
    )
    draw.add_to(m)

    # Add grid layer (we'll filter after we get drawn bbox)
    layer_placeholder = folium.FeatureGroup(name="Grid (filtered)")
    layer_placeholder.add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)

    st_map = st_folium(m, height=720, use_container_width=True, returned_objects=["last_active_drawing"])

# Parse drawn rectangle -> bbox in lon/lat
drawn_bbox = None
if st_map and st_map.get("last_active_drawing"):
    try:
        geom = st_map["last_active_drawing"]["geometry"]
        if geom and geom.get("type") == "Polygon":
            coords = geom["coordinates"][0]  # outer ring
            xs = [pt[0] for pt in coords]
            ys = [pt[1] for pt in coords]
            drawn_bbox = [min(xs), min(ys), max(xs), max(ys)]
    except Exception:
        drawn_bbox = None

# Final filter: text -> bbox
features_filtered = filter_by_bbox(features_text, drawn_bbox)

# Rebuild the map now with filtered layer (small hack: render a second st_folium with overlay)
with col_map:
    m2 = folium.Map(location=[20.59, 78.96], zoom_start=4, tiles="OpenStreetMap")
    if basemap == "Esri Satellite":
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{x}/{y}",
            attr="Tiles © Esri"
        ).add_to(m2)

    styled_geojson_layer(features_filtered).add_to(m2)
    folium.LayerControl(collapsed=True).add_to(m2)
    st_folium(m2, height=720, use_container_width=True, key="map2")

with col_table:
    st.subheader("Selection summary")
    st.write(f"Tiles shown: **{len(features_filtered)}**")
    if len(features_filtered) > 0:
        # Prepare downloads
        fc = to_geojson(features_filtered)
        geojson_bytes = io.BytesIO(json.dumps(fc).encode("utf-8"))
        csv_rows = to_csv_rows(features_filtered)
        # Build CSV
        import csv
        csv_buf = io.StringIO()
        writer = csv.DictWriter(csv_buf, fieldnames=["name","epsg","minx","miny","maxx","maxy"])
        writer.writeheader()
        writer.writerows(csv_rows)
        st.download_button("⬇️ Download GeoJSON", data=geojson_bytes.getvalue(), file_name="s2_tiles.geojson", mime="application/geo+json")
        st.download_button("⬇️ Download CSV", data=csv_buf.getvalue(), file_name="s2_tiles.csv", mime="text/csv")

    st.markdown("**Tips**")
    st.markdown("- Type partial IDs (e.g. `43P`) to filter a region.\n"
                "- Draw a rectangle to select tiles by area.\n"
                "- Switch basemap to satellite for context.")

st.caption("Data: UNPKG sentinel-2-grid GeoJSON (bencevans) or Zenodo GeoJSON. "
           "This tool approximates rectangle selection via bbox intersection (fast & lightweight).")