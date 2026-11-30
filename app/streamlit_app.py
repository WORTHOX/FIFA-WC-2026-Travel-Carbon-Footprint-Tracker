"""
============================================================
streamlit_app.py — Interactive Multi-Tournament Dashboard
============================================================
PURPOSE:
    5-tab web app for exploring and planning FIFA World Cup travel.
    
    Tab 1: Schedule optimizer and auditor
    Tab 2: Historical Explorer
    Tab 3: Venue and team map
    Tab 4: Fan travel and uncertainty
    Tab 5: Legacy scenario comparison

OWNER: Atharva Baikar (M5: Days 13-15)
RUN:   streamlit run app/streamlit_app.py
============================================================
"""

import os
import sys

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.io as pio

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.optimization.event_impact import event_impact
from src.optimization.schedule_auditor import (
    load_official_openfootball_assignment,
    INTERACTIVE_SEARCH_SECONDS,
    build_schedule_output,
    check_cp_sat_runtime,
    evaluate_assignment,
    load_2026_inputs,
    optimize_2026_schedule,
    parse_submitted_assignment,
    recommend_single_swaps,
    score_submitted_schedule,
    team_travel_breakdown,
)

# ----------------------------------------------------------
# PAGE CONFIG
# ----------------------------------------------------------
st.set_page_config(
    page_title="World Cup Carbon Console",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
GOLD_DIR = os.path.join(PROJECT_ROOT, "data", "gold")
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")
PIXEL_ART_PATH = os.path.join(PROJECT_ROOT, "app", "static", "pixel_stadium_route.png")

pio.templates.default = "plotly_dark"

st.markdown(
    """
    <style>
    :root {
        --console-bg: #080c10;
        --console-panel: #10171c;
        --console-raised: #172127;
        --console-line: #23333b;
        --console-paper: #e8f0ed;
        --console-muted: #90a09f;
        --console-dim: #627173;
        --console-cyan: #62e7d2;
        --console-blue: #62a8ff;
        --console-green: #a6ed8c;
        --console-amber: #f3bd68;
        --console-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        --console-sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    [data-testid="stAppViewContainer"] {
        color: var(--console-paper);
        background-color: var(--console-bg);
        background-image:
            linear-gradient(rgba(176, 225, 218, .025) 1px, transparent 1px),
            linear-gradient(90deg, rgba(176, 225, 218, .025) 1px, transparent 1px);
        background-size: 34px 34px;
    }
    [data-testid="stHeader"] { background: rgba(8, 12, 16, .92); }
    [data-testid="stMainBlockContainer"] {
        max-width: 1600px;
        padding-top: 1.1rem;
        padding-bottom: 3rem;
    }
    html, body, [class*="css"] { font-family: var(--console-sans); }
    .stApp h1, .stApp h2, .stApp h3, [data-testid="stSidebar"] h1 {
        color: var(--console-paper) !important;
        letter-spacing: -.035em;
    }
    h1 { font-size: clamp(1.8rem, 3vw, 2.7rem) !important; }
    h2 { font-size: 1.35rem !important; margin-top: 1.1rem !important; }
    p, label, [data-testid="stCaptionContainer"] { color: var(--console-muted); }
    [data-testid="stSidebar"] {
        background: #0c1217;
        border-right: 1px solid var(--console-line);
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: var(--console-muted); }
    [data-testid="stTabs"] [data-baseweb="tab-list"] {
        gap: 5px;
        border-bottom: 1px solid var(--console-line);
    }
    [data-testid="stTabs"] button[data-baseweb="tab"] {
        min-height: 46px;
        padding: 0 15px;
        color: var(--console-muted);
        font-family: var(--console-mono);
        font-size: .76rem;
        letter-spacing: .035em;
        border-bottom: 2px solid transparent;
        transition: color .16s ease, background .16s ease, border-color .16s ease;
    }
    [data-testid="stTabs"] button[data-baseweb="tab"]:hover {
        color: var(--console-paper);
        background: rgba(98, 231, 210, .055);
    }
    [data-testid="stTabs"] button[aria-selected="true"] {
        color: var(--console-cyan) !important;
        border-bottom-color: var(--console-cyan) !important;
    }
    [data-testid="stMetric"] {
        min-height: 108px;
        padding: 15px 18px;
        background: rgba(16, 23, 28, .88);
        border: 1px solid var(--console-line);
        border-top: 2px solid var(--console-cyan);
    }
    [data-testid="stMetricLabel"] p {
        color: var(--console-muted);
        font-family: var(--console-mono);
        font-size: .7rem;
        letter-spacing: .07em;
        text-transform: uppercase;
    }
    [data-testid="stMetricValue"] {
        color: var(--console-paper);
        font-family: var(--console-mono);
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stPlotlyChart"] {
        border: 1px solid rgba(92, 122, 128, .3);
        background: rgba(16, 23, 28, .72);
    }
    [data-testid="stDataFrame"] { border: 1px solid var(--console-line); }
    [data-testid="stFileUploader"] section {
        background: rgba(16, 23, 28, .75);
        border: 1px dashed #35525b;
    }
    .stButton > button, .stDownloadButton > button {
        min-height: 42px;
        border-radius: 3px;
        border: 1px solid #347a78;
        background: #123532;
        color: #d8fff5;
        font-family: var(--console-mono);
        font-size: .76rem;
        letter-spacing: .025em;
        transition: transform .16s ease, border-color .16s ease, background .16s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover {
        border-color: var(--console-cyan);
        background: #184742;
        transform: translateY(-1px);
    }
    [data-testid="stSelectbox"], [data-testid="stSlider"], [data-testid="stNumberInput"] {
        color: var(--console-paper);
    }
    [data-testid="stSlider"] [role="slider"] {
        background-color: var(--console-cyan) !important;
        border-color: var(--console-cyan) !important;
    }
    [data-testid="stAlert"] { border-radius: 3px; }
    .console-eyebrow, .console-meta, .console-status, .console-route-label {
        font-family: var(--console-mono);
        letter-spacing: .09em;
        text-transform: uppercase;
    }
    .console-eyebrow { color: var(--console-cyan); font-size: .68rem; }
    .console-meta { color: var(--console-muted); font-size: .68rem; }
    .console-status {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        color: var(--console-amber);
        font-size: .68rem;
    }
    .console-status::before {
        content: "";
        width: 7px;
        height: 7px;
        background: var(--console-amber);
        box-shadow: 0 0 10px rgba(243, 189, 104, .5);
    }
    .pixel-route-track {
        position: relative;
        height: 12px;
        margin: -8px 9% 0 4%;
        border-top: 1px dashed rgba(98, 231, 210, .48);
    }
    .pixel-route-track::after {
        content: "";
        position: absolute;
        top: -4px;
        left: 0;
        width: 6px;
        height: 6px;
        background: var(--console-cyan);
        box-shadow: 0 0 12px rgba(98, 231, 210, .85);
        animation: route-flight 5.5s linear infinite;
    }
    [data-testid="stImage"] img {
        max-width: 100%;
        image-rendering: pixelated;
        filter: drop-shadow(0 8px 24px rgba(0, 0, 0, .35));
        animation: stadium-float 7s ease-in-out infinite;
    }
    @keyframes route-flight {
        from { left: 0; }
        to { left: calc(100% - 6px); }
    }
    @keyframes stadium-float {
        0%, 100% { transform: translateY(0); }
        50% { transform: translateY(-5px); }
    }
    @media (max-width: 800px) {
        [data-testid="stMainBlockContainer"] { padding: .8rem 1rem 2rem; }
        [data-testid="stTabs"] button[data-baseweb="tab"] { padding: 0 8px; font-size: .65rem; }
        .pixel-route-track { margin-right: 3%; }
    }
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important; scroll-behavior: auto !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------
# DATA LOADING (cached so it only loads once)
# ----------------------------------------------------------
@st.cache_data
def load_venues():
    """Load the 58-row venue lookup table."""
    path = os.path.join(REFERENCE_DIR, "dim_worldcup_venues_2010_2026.csv")
    return pd.read_csv(path)

@st.cache_data
def load_macro():
    """Load the 5-tournament macro benchmark table."""
    path = os.path.join(REFERENCE_DIR, "dim_tournament_macro.csv")
    return pd.read_csv(path)

@st.cache_data
def load_travel_legs():
    """Load Silver travel legs if available."""
    path = os.path.join(SILVER_DIR, "silver_team_travel_legs.parquet")
    if os.path.exists(path):
        return pd.read_parquet(path)
    return None

@st.cache_data
def load_spectator_emissions():
    """Load spectator emission results."""
    path = os.path.join(SILVER_DIR, "silver_spectator_emissions.parquet")
    if os.path.exists(path):
        return pd.read_parquet(path)
    return None

@st.cache_data
def load_monte_carlo():
    """Load Monte Carlo simulation results."""
    path = os.path.join(SILVER_DIR, "silver_monte_carlo_results.parquet")
    if os.path.exists(path):
        return pd.read_parquet(path)
    return None


# ----------------------------------------------------------
# APP HEADER AND SIDEBAR
# ----------------------------------------------------------
hero_copy, hero_art = st.columns([1.2, .8], gap="large")
with hero_copy:
    st.markdown('<div class="console-eyebrow">WORLD CUP / TRAVEL INTELLIGENCE</div>', unsafe_allow_html=True)
    st.title("Carbon & logistics console")
    st.caption("Audit fixture movement, compare venue plans, and inspect the assumptions behind each result.")
    st.markdown(
        '<div class="console-meta">2026 EDITION &nbsp; / &nbsp; 104 MATCHES &nbsp; / &nbsp; 16 HOST VENUES &nbsp; / &nbsp; TEAM TRAVEL MODEL</div>',
        unsafe_allow_html=True,
    )
with hero_art:
    st.image(PIXEL_ART_PATH, width=430, caption="2026 host network · pixel route scene")
    st.markdown('<div class="pixel-route-track" aria-hidden="true"></div>', unsafe_allow_html=True)

st.markdown('<div style="height:1px;background:#23333b;margin:8px 0 22px"></div>', unsafe_allow_html=True)
st.sidebar.markdown('<div class="console-eyebrow">WC26 / OPERATIONS</div>', unsafe_allow_html=True)
st.sidebar.title("Travel console")
st.sidebar.markdown('<span class="console-status">FIXTURE LOCATION DATA INCOMPLETE</span>', unsafe_allow_html=True)
st.sidebar.caption("Venue assignments are generated as a counterfactual until the source schedule is reconciled.")

# Color palette for tournaments
COLORS = {
    2010: "#009B3A",  # South Africa green
    2014: "#FFD700",  # Brazil gold
    2018: "#D52B1E",  # Russia red
    2022: "#8D1F3D",  # Qatar maroon
    2026: "#002868",  # USA blue
}


# ----------------------------------------------------------
# TAB LAYOUT
# ----------------------------------------------------------
optimizer_tab, history_tab, venue_tab, fan_tab, scenario_tab = st.tabs([
    "01 / Schedule optimizer",
    "02 / Historical explorer",
    "03 / Venue map",
    "04 / Fan travel",
    "05 / Scenarios",
])


# ============================================================
# TAB 2: Historical Explorer
# ============================================================
with history_tab:
    st.header("Historical Tournament Comparison (2010–2026)")
    
    macro = load_macro()
    
    # --- KPI Cards ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Tournaments", "5", help="2010, 2014, 2018, 2022, 2026")
    with col2:
        total_matches = macro["matches"].sum()
        st.metric("Total Matches", f"{total_matches:,}")
    with col3:
        total_attendance = macro["total_ticketed_attendance"].sum()
        st.metric("Total Attendance", f"{total_attendance/1e6:.1f}M")
    with col4:
        total_co2e = macro["benchmark_total_tco2e"].sum()
        st.metric("Total CO₂e", f"{total_co2e/1e6:.1f} Mt")
    
    st.markdown("---")
    
    # --- Tournament Benchmark Chart ---
    col_left, col_right = st.columns(2)
    
    with col_left:
        st.subheader("Total CO₂e by Tournament")
        fig_co2 = px.bar(
            macro,
            x="tournament_year",
            y="benchmark_total_tco2e",
            color="tournament_year",
            color_discrete_map={y: COLORS[y] for y in COLORS},
            labels={"benchmark_total_tco2e": "Total CO₂e (tonnes)", "tournament_year": "Year"},
            text_auto=True,
        )
        fig_co2.update_layout(showlegend=False, height=400)
        fig_co2.update_traces(texttemplate="%{y:,.0f}", textposition="outside")
        st.plotly_chart(fig_co2, use_container_width=True)
    
    with col_right:
        st.subheader("Total Attendance by Tournament")
        fig_att = px.bar(
            macro,
            x="tournament_year",
            y="total_ticketed_attendance",
            color="tournament_year",
            color_discrete_map={y: COLORS[y] for y in COLORS},
            labels={"total_ticketed_attendance": "Attendance", "tournament_year": "Year"},
            text_auto=True,
        )
        fig_att.update_layout(showlegend=False, height=400)
        fig_att.update_traces(texttemplate="%{y:,.0f}", textposition="outside")
        st.plotly_chart(fig_att, use_container_width=True)
    
    # --- Data Table ---
    st.subheader("Tournament Summary Data")
    display_cols = [
        "tournament_year", "host_country", "teams", "matches",
        "total_ticketed_attendance", "benchmark_total_tco2e",
    ]
    st.dataframe(
        macro[display_cols].rename(columns={
            "tournament_year": "Year",
            "host_country": "Host",
            "teams": "Teams",
            "matches": "Matches",
            "total_ticketed_attendance": "Attendance",
            "benchmark_total_tco2e": "Total CO₂e (t)",
        }),
        use_container_width=True,
        hide_index=True,
    )


# ============================================================
# TAB 3: Venue & Team Map
# ============================================================
with venue_tab:
    st.header("World Cup Venues — Interactive Map")
    
    venues = load_venues()
    
    # Year selector
    selected_year = st.selectbox(
        "Select Tournament Year",
        options=[2010, 2014, 2018, 2022, 2026],
        index=4,  # Default to 2026
    )
    
    year_venues = venues[venues["tournament_year"] == selected_year]
    
    # --- Map ---
    fig_map = px.scatter_geo(
        year_venues,
        lat="venue_lat",
        lon="venue_lon",
        text="stadium_name",
        hover_name="stadium_name",
        hover_data={
            "city_clean": True,
            "country": True,
            "capacity": True,
            "airport_iata": True,
            "venue_lat": False,
            "venue_lon": False,
        },
        size="capacity",
        size_max=20,
        color="regional_hub",
        title=f"FIFA World Cup {selected_year} — {len(year_venues)} Venues",
    )
    fig_map.update_geos(
        showcountries=True,
        countrycolor="lightgray",
        showcoastlines=True,
        fitbounds="locations",
    )
    fig_map.update_layout(height=500, margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig_map, use_container_width=True)
    
    # --- Venue Table ---
    st.subheader(f"Venue Details — {selected_year}")
    st.dataframe(
        year_venues[["venue_id", "stadium_name", "city_clean", "country",
                      "regional_hub", "capacity", "airport_iata"]].rename(columns={
            "venue_id": "ID",
            "stadium_name": "Stadium",
            "city_clean": "City",
            "country": "Country",
            "regional_hub": "Hub",
            "capacity": "Capacity",
            "airport_iata": "Airport",
        }),
        use_container_width=True,
        hide_index=True,
    )
    
    # Travel legs map (if data exists)
    legs = load_travel_legs()
    if legs is not None:
        st.markdown("---")
        st.subheader("Team Travel Legs")
        
        year_legs = legs[legs["tournament_year"] == selected_year]
        if len(year_legs) > 0:
            teams = sorted(year_legs["team_code"].unique())
            selected_team = st.selectbox("Select Team", teams)
            
            team_legs = year_legs[year_legs["team_code"] == selected_team]
            
            st.dataframe(
                team_legs[["match_date", "origin_venue_id", "dest_venue_id",
                           "distance_km", "transport_mode", "team_co2e_kg", "rest_days"]].rename(columns={
                    "match_date": "Date",
                    "origin_venue_id": "From",
                    "dest_venue_id": "To",
                    "distance_km": "Distance (km)",
                    "transport_mode": "Mode",
                    "team_co2e_kg": "CO₂e (kg)",
                    "rest_days": "Rest Days",
                }),
                use_container_width=True,
                hide_index=True,
            )
            
            total_km = team_legs["distance_km"].sum()
            total_co2e = team_legs["team_co2e_kg"].sum()
            st.info(f"**{selected_team}** in {selected_year}: {total_km:,.0f} km traveled, {total_co2e:,.0f} kg CO₂e")
    else:
        st.info("💡 Run `make silver` to generate travel leg data for the itinerary tracker.")


# ============================================================
# TAB 4: Spectator & Monte Carlo
# ============================================================
with fan_tab:
    st.header("Spectator Travel Emission Model & Monte Carlo")
    
    spectator_data = load_spectator_emissions()
    mc_data = load_monte_carlo()
    
    if spectator_data is not None:
        # --- Spectator Segment Breakdown ---
        st.subheader("Spectator Emission Breakdown (2026)")
        
        col1, col2, col3 = st.columns(3)
        for i, (_, row) in enumerate(spectator_data.iterrows()):
            with [col1, col2, col3][i]:
                st.metric(
                    row["segment"],
                    f"{row['total_co2e_tonnes']/1e6:.2f} Mt",
                    f"{row['spectator_count']:,.0f} fans",
                )
        
        total_mt = spectator_data["total_co2e_tonnes"].sum() / 1e6
        st.success(f"**Total Spectator Emissions: {total_mt:.2f} Mt CO₂e**")
        
        # Pie chart
        fig_pie = px.pie(
            spectator_data,
            values="total_co2e_tonnes",
            names="segment",
            title="Spectator CO₂e by Travel Segment",
            color_discrete_sequence=["#002868", "#BF0A30", "#009B3A"],
        )
        fig_pie.update_layout(height=400)
        st.plotly_chart(fig_pie, use_container_width=True)
    
    if mc_data is not None:
        st.markdown("---")
        st.subheader("Monte Carlo Sensitivity Analysis (10,000 iterations)")
        
        mc_values = mc_data["total_spectator_co2e_mt"]
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Mean", f"{mc_values.mean():.2f} Mt")
        with col2:
            st.metric("Median", f"{mc_values.median():.2f} Mt")
        with col3:
            st.metric("95% CI Lower", f"{mc_values.quantile(0.025):.2f} Mt")
        with col4:
            st.metric("95% CI Upper", f"{mc_values.quantile(0.975):.2f} Mt")
        
        # Histogram
        fig_hist = px.histogram(
            mc_data,
            x="total_spectator_co2e_mt",
            nbins=60,
            title="Monte Carlo Distribution of Spectator CO₂e",
            labels={"total_spectator_co2e_mt": "Total Spectator CO₂e (Mt)"},
            color_discrete_sequence=["#002868"],
        )
        
        # Add CI lines
        ci_low = mc_values.quantile(0.025)
        ci_high = mc_values.quantile(0.975)
        fig_hist.add_vline(x=ci_low, line_dash="dash", line_color="red",
                           annotation_text=f"2.5%: {ci_low:.2f}")
        fig_hist.add_vline(x=ci_high, line_dash="dash", line_color="red",
                           annotation_text=f"97.5%: {ci_high:.2f}")
        fig_hist.add_vline(x=mc_values.mean(), line_dash="solid", line_color="green",
                           annotation_text=f"Mean: {mc_values.mean():.2f}")
        
        fig_hist.update_layout(height=450)
        st.plotly_chart(fig_hist, use_container_width=True)
    
    if spectator_data is None and mc_data is None:
        st.info("💡 Run `python src/models/spectator_model.py` to generate spectator data.")


# ============================================================
# TAB 5: Scenario Comparison
# ============================================================
with scenario_tab:
    st.header("Legacy 2026 What-If Estimate")
    st.warning(
        "This tab uses the project's earlier fixed 7.77 Mt baseline and assumed percentage savings. "
        "These sliders are not connected to the CP-SAT venue optimizer and are not a validated emissions forecast."
    )
    
    macro = load_macro()
    
    # --- Interactive Sliders ---
    st.subheader("Adjust Scenario Parameters")
    
    col1, col2 = st.columns(2)
    with col1:
        cluster_pct = st.slider(
            "Regional Hub Clustering (%)",
            min_value=0, max_value=100, value=100,
            help="100% = full clustering. 0% = official schedule."
        )
    with col2:
        rail_threshold = st.slider(
            "Rail Shift Threshold (km)",
            min_value=0, max_value=1000, value=500,
            help="Flights below this distance replaced with rail."
        )
    
    # --- Calculate scenarios based on sliders ---
    # Official baseline (from macro table)
    official_co2e_mt = 7.77  # Mt CO₂e
    
    # Clustered savings: up to -14.7% at 100% clustering
    cluster_saving = official_co2e_mt * 0.147 * (cluster_pct / 100)
    clustered_co2e_mt = official_co2e_mt - cluster_saving
    
    # Rail savings: proportional to threshold (base = 500 km → -0.45%)
    rail_saving = official_co2e_mt * 0.0045 * (rail_threshold / 500)
    rail_co2e_mt = official_co2e_mt - rail_saving
    
    # Combined
    combined_co2e_mt = official_co2e_mt - cluster_saving - rail_saving
    
    # --- Display Results ---
    st.markdown("---")
    st.subheader("Scenario Results")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Official", f"{official_co2e_mt:.2f} Mt", "Baseline")
    with col2:
        delta_c = clustered_co2e_mt - official_co2e_mt
        st.metric("Clustered", f"{clustered_co2e_mt:.2f} Mt",
                   f"{delta_c:.2f} Mt ({delta_c/official_co2e_mt*100:.1f}%)")
    with col3:
        delta_r = rail_co2e_mt - official_co2e_mt
        st.metric("Rail Shift", f"{rail_co2e_mt:.2f} Mt",
                   f"{delta_r:.3f} Mt ({delta_r/official_co2e_mt*100:.2f}%)")
    with col4:
        delta_both = combined_co2e_mt - official_co2e_mt
        st.metric("Combined", f"{combined_co2e_mt:.2f} Mt",
                   f"{delta_both:.2f} Mt ({delta_both/official_co2e_mt*100:.1f}%)")
    
    # --- Scenario Bar Chart ---
    scenario_df = pd.DataFrame({
        "Scenario": ["Official", "Hub Clustered", "Rail Shift", "Combined"],
        "CO₂e (Mt)": [official_co2e_mt, clustered_co2e_mt, rail_co2e_mt, combined_co2e_mt],
    })
    
    fig_scenario = px.bar(
        scenario_df,
        x="Scenario",
        y="CO₂e (Mt)",
        color="Scenario",
        color_discrete_sequence=["#002868", "#009B3A", "#FFD700", "#BF0A30"],
        title="2026 Scenario Emissions Comparison",
        text_auto=".2f",
    )
    fig_scenario.update_layout(showlegend=False, height=400)
    st.plotly_chart(fig_scenario, use_container_width=True)
    
    # --- Historical Context ---
    st.markdown("---")
    st.subheader("Historical Context — All 5 Tournaments")
    
    hist_df = pd.DataFrame({
        "Tournament": ["2010 South Africa", "2014 Brazil", "2018 Russia",
                       "2022 Qatar", "2026 Official", "2026 Clustered"],
        "CO₂e (Mt)": [2.75, 2.72, 2.16, 3.63, official_co2e_mt, clustered_co2e_mt],
        "Teams": [32, 32, 32, 32, 48, 48],
    })
    
    fig_hist = px.bar(
        hist_df,
        x="Tournament",
        y="CO₂e (Mt)",
        color="Teams",
        color_continuous_scale=["#009B3A", "#002868"],
        title="Carbon Footprint Across 5 World Cups + Clustered Scenario",
        text_auto=".2f",
    )
    fig_hist.update_layout(height=400)
    st.plotly_chart(fig_hist, use_container_width=True)


# ============================================================
# TAB 1: Schedule Optimizer & Auditor
# ============================================================
with optimizer_tab:
    st.header("2026 Match-to-Venue Optimizer")
    st.markdown(
        "Assign 104 fixtures to 16 stadiums and minimize modeled travel emissions "
        "for the teams. Compare the resulting change with the estimated tournament footprint."
    )

    try:
        optimizer_inputs = load_2026_inputs()
    except (FileNotFoundError, ValueError, KeyError) as exc:
        st.error(f"The 2026 planning inputs could not be loaded: {exc}")
    else:
        st.warning(optimizer_inputs.data_warnings[0])
        with st.expander("Input and model limits"):
            for warning in optimizer_inputs.data_warnings[1:]:
                st.write(f"• {warning}")
            st.write(
                f"The fixture provides at least {optimizer_inputs.minimum_rest_hours} hours "
                "between listed team kickoffs; it does not include travel-time or recovery buffers."
            )
            st.caption(
                "Capacity floors are configurable planning screens based on the indicative "
                "2026 bid guide. They are not represented as final FIFA hosting rules."
            )

        template = optimizer_inputs.schedule[
            ["match_id", "match_date", "match_time", "round", "group", "team1", "team2"]
        ].copy()
        template["venue_id"] = ""
        template["host_city"] = ""
        st.download_button(
            "Download schedule template",
            template.to_csv(index=False).encode("utf-8"),
            file_name="fifa_2026_schedule_assignment_template.csv",
            mime="text/csv",
        )

        uploaded_file = st.file_uploader(
            "Optional: upload a completed assignment to score and check swaps",
            type=["csv"],
            help="Keep every match_id from the downloaded template and fill venue_id or host_city.",
            key="optimizer_schedule_upload",
        )
        submitted_assignment = None
        if uploaded_file is not None:
            try:
                submitted_assignment = parse_submitted_assignment(
                    optimizer_inputs, pd.read_csv(uploaded_file)
                )
            except (ValueError, pd.errors.ParserError) as exc:
                st.error(f"Uploaded schedule could not be evaluated: {exc}")

        solve_seconds = st.select_slider(
            "CP-SAT search budget (seconds)", options=INTERACTIVE_SEARCH_SECONDS, value=20
        )
        if st.button("Optimize venue assignments", type="primary", key="run_schedule_optimizer"):
            st.session_state["schedule_optimizer_result"] = None
            runtime_ready, runtime_error = check_cp_sat_runtime()
            if not runtime_ready:
                st.error(
                    "The CP-SAT solver is unavailable in this Python environment. "
                    "The dashboard is still available, but venue optimization cannot run here."
                )
                if runtime_error:
                    st.caption(f"Solver startup detail: {runtime_error}")
            else:
                try:
                    with st.spinner("Searching for a feasible reference and a lower-travel assignment…"):
                        st.session_state["schedule_optimizer_result"] = optimize_2026_schedule(
                            optimizer_inputs, solve_seconds, interactive=True
                        )
                except (ValueError, RuntimeError) as exc:
                    st.error(f"Optimization did not complete: {exc}")

        result = st.session_state.get("schedule_optimizer_result")
        if result is not None:
            reference = result.high_travel_reference
            best = result.best_found
            metric_cols = st.columns(3)
            metric_cols[0].metric("Suggested team emissions", f"{best.carbon_kg / 1000:,.1f} t CO₂e")
            metric_cols[1].metric("Team inter-match distance", f"{best.distance_km:,} km")
            if reference is not None:
                metric_cols[2].metric("Saved vs high-carbon reference",
                                      f"{(reference.carbon_kg - best.carbon_kg) / 1000:,.1f} t CO₂e")
            original_team = evaluate_assignment(optimizer_inputs, load_official_openfootball_assignment(optimizer_inputs))["carbon"]["team_kg"]
            impact = event_impact(original_team, best.carbon_kg)
            st.write(
                f"Estimated event footprint: {impact['original_event_kg'] / 1000:,.0f} → "
                f"{impact['compared_event_kg'] / 1000:,.0f} t CO₂e ({impact['event_reduction_pct']:.3f}% reduction). "
                "Both schedules use the same estimated spectator round trips and other event activities."
            )
            gap = best.relative_gap
            gap_text = f"{gap:.1%}" if gap is not None else "unavailable"
            st.caption(
                f"Best solver status: {best.status}; solve time: {best.solve_seconds:.1f}s; "
                f"best-solution gap: {gap_text}. "
                "Only an OPTIMAL result proves the minimum for its objective."
            )
            if reference is not None:
                st.caption(
                    f"Reference status: {reference.status}; solve time: {reference.solve_seconds:.1f}s. "
                    "Only an OPTIMAL reference solve proves the maximum."
                )
            elif result.reference_error:
                st.info(f"A feasible high-travel reference was not found: {result.reference_error}")

            optimized_schedule = build_schedule_output(optimizer_inputs, best.assignment)
            st.download_button(
                "Download optimized assignment",
                optimized_schedule.to_csv(index=False).encode("utf-8"),
                file_name="fifa_2026_optimized_schedule.csv",
                mime="text/csv",
                key="download_optimized_schedule",
            )
            if reference is not None:
                reference_schedule = build_schedule_output(optimizer_inputs, reference.assignment)
                st.download_button(
                    "Download feasible reference assignment",
                    reference_schedule.to_csv(index=False).encode("utf-8"),
                    file_name="fifa_2026_high_travel_reference.csv",
                    mime="text/csv",
                    key="download_reference_schedule",
                )

            venue_counts = optimized_schedule.groupby(
                ["host_city", "regional_cluster", "venue_id", "stadium_name"], as_index=False
            ).size().rename(columns={"size": "matches"})
            venue_map = optimizer_inputs.venues[
                ["host_city", "latitude", "longitude", "regional_cluster_zone"]
            ].merge(venue_counts, on="host_city", how="left")
            fig_assignment = px.scatter_geo(
                venue_map,
                lat="latitude",
                lon="longitude",
                text="host_city",
                size="matches",
                color="regional_cluster_zone",
                hover_data={"stadium_name": True, "matches": True, "latitude": False, "longitude": False},
                title="Optimized match allocation by host city",
            )
            fig_assignment.update_geos(showcountries=True, fitbounds="locations")
            fig_assignment.update_layout(height=420)
            st.plotly_chart(fig_assignment, use_container_width=True)

            st.subheader("Match allocation")
            st.dataframe(
                optimized_schedule[
                    ["match_id", "match_date", "round", "group", "team1", "team2", "host_city", "stadium_name"]
                ],
                use_container_width=True,
                hide_index=True,
            )

            team_results = team_travel_breakdown(optimizer_inputs, best.assignment)
            if submitted_assignment is not None:
                submitted_check = evaluate_assignment(optimizer_inputs, submitted_assignment)
                if submitted_check["feasible"]:
                    submitted_score = (
                        score_submitted_schedule(
                            submitted_check["carbon"]["total_kg"], reference.carbon_kg, best.carbon_kg
                        )
                        if reference is not None
                        else None
                    )
                    st.subheader("Submitted schedule score")
                    score_text = f"{submitted_score:.0f} / 100" if submitted_score is not None else "Not scoreable"
                    st.metric("Team travel carbon score", score_text)
                    if reference is None:
                        st.caption("The score needs a feasible high-travel reference, which the solver did not find.")
                    elif submitted_score is None:
                        st.caption(
                            "The submitted emissions are outside the current benchmark range; "
                            "the score is withheld until the comparison is reconciled."
                        )
                    else:
                        st.caption(
                            "The score uses the team travel CO₂e of the submitted, reference and suggested schedules."
                        )
                    submitted_teams = team_travel_breakdown(optimizer_inputs, submitted_assignment).rename(
                        columns={"team_geodesic_km": "submitted_km"}
                    )
                    team_results = team_results.merge(submitted_teams, on=["team", "travel_legs"])
                    team_results["km_saved_vs_submitted"] = team_results["submitted_km"] - team_results["team_geodesic_km"]
                    st.subheader("Team travel by team")
                    st.dataframe(team_results, use_container_width=True, hide_index=True)
                    assignment_key = tuple(sorted(submitted_assignment.items()))
                    if st.button("Find improving legal swaps", key="find_schedule_swaps"):
                        with st.spinner("Checking venue swaps against the schedule constraints…"):
                            st.session_state["schedule_swap_key"] = assignment_key
                            st.session_state["schedule_swaps"] = recommend_single_swaps(
                                optimizer_inputs, submitted_assignment
                            )
                    if st.session_state.get("schedule_swap_key") == assignment_key:
                        st.subheader("Feasible single-swap suggestions")
                        swaps = st.session_state["schedule_swaps"]
                        if swaps.empty:
                            st.info("No improving legal two-match swaps were found in the submitted schedule.")
                        else:
                            st.dataframe(swaps, use_container_width=True, hide_index=True)
                else:
                    st.error("Uploaded schedule is not feasible under the selected planning constraints.")
                    for violation in submitted_check["violations"][:20]:
                        st.write(f"• {violation}")

            if submitted_assignment is None:
                st.subheader("Team travel by team")
                st.dataframe(team_results, use_container_width=True, hide_index=True)
            st.info(
                f"Team travel uses proxy home airports and a {optimizer_inputs.costs.hours} h minimum stadium kickoff interval."
            )


# ----------------------------------------------------------
# FOOTER
# ----------------------------------------------------------
st.markdown("---")
st.markdown(
    "<div style='text-align: center; color: gray;'>"
    "FIFA WC2026 Carbon Tracker — Team 4 (PID-4) | "
    "Prisha Kumar, Aryan Dalvi, Sumit Prasad, Atharva Baikar | "
    "M.Tech AIML Capstone Project"
    "</div>",
    unsafe_allow_html=True,
)
