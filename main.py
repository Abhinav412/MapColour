import streamlit as st # type: ignore
import folium # type: ignore
from streamlit_folium import st_folium # type: ignore
import json
import os
import pandas as pd
from dotenv import load_dotenv
import plotly.express as px # type: ignore
import utils
import regions
import country_catalog

load_dotenv()

@st.cache_data(ttl=30, show_spinner=False)
def load_country_colors():
    return utils.load_country_data()

def format_country_option(value):
    if value is None:
        return "None"
    country_id = country_catalog.resolve_country(value)
    if not country_id:
        return f"{value} (unmatched)"
    return f"{country_catalog.country_name(country_id)} ({country_id})"

@st.cache_data(ttl=3600)
def get_geojson_data():
    with st.spinner("Loading map data..."):
        local_path = os.path.join(os.path.dirname(__file__), 'world_countries_simplified.json')
        if os.path.exists(local_path):
            with open(local_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return add_country_display_names(data)
        local_path = os.path.join(os.path.dirname(__file__), 'world_countries.json')
        if os.path.exists(local_path):
            with open(local_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return add_country_display_names(data)
        
        import requests
        url = "https://raw.githubusercontent.com/python-visualization/folium/master/examples/data/world-countries.json"
        response = requests.get(url)
        return add_country_display_names(response.json())

def add_country_display_names(geojson):
    for feature in geojson['features']:
        properties = feature['properties']
        country_id = country_catalog.resolve_country(properties['name'])
        properties['display_name'] = country_catalog.country_name(country_id) if country_id else properties['name']
    return geojson

def refresh_colors(force=False):
    if force:
        load_country_colors.clear()
    try:
        colors, migration_required, issues = load_country_colors()
        st.session_state.country_colors = colors
        st.session_state.country_migration_required = migration_required
        st.session_state.country_data_issues = issues
        st.session_state.country_data_error = False
    except Exception:
        st.session_state.country_colors = {}
        st.session_state.country_data_error = True

if 'admin_authenticated' not in st.session_state:
    st.session_state.admin_authenticated = False
refresh_colors()
if 'selected_region' not in st.session_state:
    st.session_state.selected_region = "All Regions"
if 'search_focus' not in st.session_state:
    st.session_state.search_focus = None

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

st.title("Interactive World Map")

st.markdown("""
<style>
    .stApp {
        background-color: #FFF8E7;
    }
    .country-link {
        display: inline-block;
        padding: 4px 8px;
        margin: 4px;
        font-size: 14px;
        font-weight: 500;
        cursor: pointer;
        text-decoration: none;
        color: inherit;
        white-space: nowrap;
    }
    .country-link:hover {
        text-decoration: underline;
    }
    .region-header { margin-top: 16px; margin-bottom: 8px; font-weight: 700; }
    .color-summary { margin-bottom: 12px; font-size: 14px; }
    .chip-container { display: flex; flex-wrap: wrap; gap: 4px; }
</style>
""", unsafe_allow_html=True)

def render_sidebar():
    """Render sidebar content (not a fragment - allows reactivity)."""
    with st.sidebar:
        st.header("Access Control")
        if st.session_state.admin_authenticated:
            st.success("Logged in as Admin")
            if st.button("Logout", key="logout_btn"):
                st.session_state.admin_authenticated = False
        else:
            password = st.text_input("Admin Password", type="password", key="password_input")
            if st.button("Login", key="login_btn"):
                if password == ADMIN_PASSWORD:
                    st.session_state.admin_authenticated = True
                else:
                    st.error("Incorrect password")
        
        st.markdown("---")
        
        if st.session_state.admin_authenticated:
            st.subheader("Admin Controls")
            if st.session_state.country_data_error:
                st.error("Country data is unavailable. Check the database connection and migration before editing.")
                return
            if st.session_state.country_migration_required:
                st.warning("The database migration is required before country colors can be edited.")
                for issue in st.session_state.country_data_issues:
                    st.warning(issue)
                return
            custom_countries = sorted(st.session_state.country_colors, key=lambda country_id: country_catalog.country_name(country_id).casefold())
            
            tab1, tab2, tab3, tab4 = st.tabs(["🎨 Color Countries", "➕ Add Country", "➖ Remove Country", "📋 View All"])
            
            with tab1:
                st.markdown("**Select a country and set its color**")
                selected_country = st.selectbox("Select country:", custom_countries, format_func=format_country_option, key="color_country", index=0 if custom_countries else None)
                selected_color_name = st.selectbox("Set color:", list(utils.COLOR_MAPPING.keys()), key="color_select")
                
                if st.button("Apply Color", width='stretch', key="apply_color_btn", disabled=not custom_countries):
                    success, msg = utils.update_country_color(selected_country, selected_color_name)
                    if success:
                        refresh_colors(force=True)
                        st.success(msg)
                    else:
                        st.error(msg)
            
            with tab2:
                st.markdown("**Add a new country to the list**")
                tracked_ids = set(st.session_state.country_colors)
                available_ids = sorted(
                    (country_id for country_id in country_catalog.get_catalog()[0] if country_id not in tracked_ids),
                    key=lambda country_id: country_catalog.country_name(country_id).casefold(),
                )
                new_country_id = st.selectbox(
                    "Country", available_ids, index=None, placeholder="Select a country",
                    format_func=format_country_option, key="new_country_id",
                )
                new_country_color = st.selectbox("Initial Color", list(utils.COLOR_MAPPING.keys()), key="new_country_color")
                
                if st.button("Add Country", width='stretch', key="add_country_btn"):
                    if new_country_id:
                        success, msg = utils.add_country(new_country_id, new_country_color)
                        if success:
                            refresh_colors(force=True)
                            st.success(msg)
                        else:
                            st.error(msg)
                    else:
                        st.warning("Please enter a country name")
            
            with tab3:
                st.markdown("**Remove a country from the list**")
                remove_country = st.selectbox("Select country to remove:", [None] + custom_countries, format_func=format_country_option, key="remove_country_select")
                
                if remove_country is not None:
                    st.warning(f"You are about to remove '{format_country_option(remove_country)}' from the list")
                    if st.button("Confirm Remove", width='stretch', key="remove_country_btn"):
                        success, msg = utils.remove_country(remove_country)
                        if success:
                            refresh_colors(force=True)
                            st.success(msg)
                        else:
                            st.error(msg)
            
            with tab4:
                st.markdown("**All Countries and Colors**")
                df = pd.DataFrame([
                    {"Country": country_catalog.country_name(country_id), "Identifier": country_id, "Color": data["color_name"]}
                    for country_id, data in st.session_state.country_colors.items()
                ], columns=["Country", "Identifier", "Color"])
                if not df.empty:
                    st.dataframe(df.sort_values("Country"), width='stretch')
                    
                    st.markdown(f"**Total: {len(df)} countries**")
                else:
                    st.info("No countries in the list")
            
            st.divider()
            
            st.markdown("**Data Management**")
            
            st.download_button("Download CSV", data=utils.export_colors_csv(st.session_state.country_colors),
                               file_name="country_colors.csv", mime="text/csv", width='stretch')

        st.caption("Only administrators can modify the map colors. All users can view.")

# Render sidebar content
render_sidebar()

# Region Filter - MAIN LEVEL (triggers full rerun on change)
with st.sidebar:
    st.subheader("📍 Region Filter")
    
    region_options = ["All Regions"] + regions.REGION_LIST
    default_region_idx = 0
    if st.session_state.selected_region in region_options:
        default_region_idx = region_options.index(st.session_state.selected_region)
    
    selected_region = st.selectbox(
        "Select Region:", 
        region_options,
        index=default_region_idx,
        key="region_filter_main"
    )
    
    st.session_state.selected_region = selected_region

def get_region_geojson(full_geojson, region_name):
    """Return filtered GeoJSON with only region's countries."""
    if region_name == "All Regions":
        return full_geojson
    countries = set(regions.get_countries_by_region(region_name))
    return {
        "type": "FeatureCollection",
        "features": [f for f in full_geojson['features']
                    if country_catalog.resolve_country(f['properties']['name']) in countries]
    }

def get_region_bounds(full_geojson, region_name):
    """Calculate geographic bounds for a region with generous padding."""
    if region_name == "All Regions":
        return None
    
    countries = set(regions.get_countries_by_region(region_name))
    bounds = []
    
    for feature in full_geojson['features']:
        if country_catalog.resolve_country(feature['properties']['name']) in countries:
            coords = feature['geometry']['coordinates']
            if feature['geometry']['type'] == 'Polygon':
                for ring in coords:
                    bounds.extend(ring)
            elif feature['geometry']['type'] == 'MultiPolygon':
                for polygon in coords:
                    for ring in polygon:
                        bounds.extend(ring)
    
    if bounds:
        lons = [c[0] for c in bounds]
        lats = [c[1] for c in bounds]
        return [[min(lats), min(lons)], [max(lats), max(lons)]]
    return None

def create_map_figure(region_geojson, country_colors, focus_country, region_name, full_geojson=None):
    """Create a Folium map from the current region and session colors."""
    map_center = [20, 0]
    map_zoom = 2

    if focus_country:
        for feature in region_geojson['features']:
            if country_catalog.resolve_country(feature['properties']['name']) == country_catalog.resolve_country(focus_country):
                coords = feature['geometry']['coordinates']
                if feature['geometry']['type'] == 'Polygon':
                    lon, lat = coords[0][0]
                elif feature['geometry']['type'] == 'MultiPolygon':
                    lon, lat = coords[0][0][0]
                map_center = [lat, lon]
                map_zoom = 5
                break

    # Calculate region bounds for fit_bounds
    region_bounds = None
    if region_name != "All Regions" and full_geojson:
        region_bounds = get_region_bounds(full_geojson, region_name)
    
    if region_bounds:
        # Use fit_bounds with generous padding (50px)
        m = folium.Map()
        m.fit_bounds(region_bounds, padding=(50, 50))
    else:
        m = folium.Map(location=map_center, zoom_start=map_zoom)

    def style_function(feature):
        country_name = feature["properties"]["name"]
        country_id = country_catalog.resolve_country(country_name)
        is_focused = bool(focus_country) and country_id == country_catalog.resolve_country(focus_country)
        
        if country_id in country_colors:
            return {
                'fillColor': country_colors[country_id]["color"],
                'color': 'grey' if is_focused else 'black',
                'weight': 2.5 if is_focused else 1.0,
                'fillOpacity': 0.9 if is_focused else 0.8,
                'stroke': True
            }
        
        return {
            'fillColor': '#FFFFFF',
            'color': 'grey' if is_focused else 'black',
            'weight': 2.5 if is_focused else 0.6,
            'fillOpacity': 0.5 if is_focused else 0.2,
            'stroke': True
        }

    folium.GeoJson(
        region_geojson,
        style_function=style_function,
        highlight_function=lambda x: {'weight': 2, 'fillOpacity': 0.8},
        tooltip=folium.GeoJsonTooltip(fields=['display_name'], aliases=['Country'])
    ).add_to(m)
    
    return m

def map_fragment():
    geojson_data = get_geojson_data()
    selected_region = st.session_state.get('selected_region', 'All Regions')
    
    # Filter GeoJSON by region for performance
    region_geojson = get_region_geojson(geojson_data, selected_region)
    
    m = create_map_figure(
        region_geojson,
        st.session_state.country_colors,
        st.session_state.get('search_focus'),
        selected_region,
        full_geojson=geojson_data
    )

    st_folium(m, width='stretch', height=500, returned_objects=[])

def render_country_chips(region_name, countries, color_name, color_hex, color_emoji):
    """Render country names as plain text without navigation."""
    if not countries:
        return
    
    # Build HTML - plain text with emoji, no navigation
    chips_html = ''.join([
        f'<span class="country-link">{color_emoji} {country_catalog.country_name(country)}</span>'
        for country in countries
    ])
    
    container_html = f'<div class="chip-container">{chips_html}</div>'
    st.markdown(container_html, unsafe_allow_html=True)

def render_region_section(region_name, data):
    """Render a complete region section with color summary and country chips."""
    st.markdown(f'<div class="region-header">{region_name} ({data["colored"]}/{data["total"]} colored)</div>', unsafe_allow_html=True)
    
    # Color summary badges
    st.markdown(f'<div class="color-summary">🟢 {data["Green"]}  🟡 {data["Yellow"]}  🔴 {data["Red"]}  ⚪ {data["White"]}</div>', unsafe_allow_html=True)
    
    colored_countries = data["countries"]
    if not colored_countries:
        st.info("No colored countries in this region")
        return
    
    # Group by color: Green → Yellow → Red → White
    color_groups = {
        "Green": (sorted([c for c in colored_countries if st.session_state.country_colors.get(c, {}).get("color_name") == "Green"]), "🟢"),
        "Yellow": (sorted([c for c in colored_countries if st.session_state.country_colors.get(c, {}).get("color_name") == "Yellow"]), "🟡"),
        "Red": (sorted([c for c in colored_countries if st.session_state.country_colors.get(c, {}).get("color_name") == "Red"]), "🔴"),
        "White": (sorted([c for c in colored_countries if st.session_state.country_colors.get(c, {}).get("color_name") == "White"]), "⚪"),
    }
    
    for color_name, (countries, color_emoji) in color_groups.items():
        if countries:
            render_country_chips(region_name, countries, color_name, utils.COLOR_MAPPING[color_name], color_emoji)
    
    st.divider()

def statistics_fragment():
    st.markdown("## 🌍 Region Statistics")
    
    # Create cache key from country_colors
    colors_key = tuple(sorted((k, v.get("color_name", "")) for k, v in st.session_state.country_colors.items()))
    region_counts = regions.get_all_regions_with_counts(colors_key)
    selected_region = st.session_state.get('selected_region', 'All Regions')
    
    if selected_region != "All Regions":
        # Show ONLY the selected region
        data = region_counts[selected_region]
        if data["colored"] > 0:
            render_region_section(selected_region, data)
        else:
            st.info(f"No colored countries in {selected_region}")
    else:
        # Show ALL regions with colored countries, expanded
        regions_with_data = [(r, region_counts[r]) for r in regions.REGION_LIST if region_counts[r]["colored"] > 0]
        
        if regions_with_data:
            for region_name, data in regions_with_data:
                render_region_section(region_name, data)
        else:
            st.info("No colored countries in any region yet")

@st.fragment(run_every=60)
def live_content():
    refresh_colors()
    if st.session_state.country_data_error:
        st.error("Country data is unavailable. Please try again later.")
        return
    if st.session_state.country_migration_required:
        st.warning("The map is in read-only mode while the country database migration is pending.")
        for issue in st.session_state.country_data_issues:
            st.warning(issue)
    map_fragment()
    statistics_fragment()


live_content()
