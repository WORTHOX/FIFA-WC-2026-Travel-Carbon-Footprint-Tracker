"""
============================================================
streamlit_app.py — Interactive Multi-Tournament Dashboard
============================================================
PURPOSE:
    4-tab web app for exploring FIFA World Cup travel data.
    
    Tab 1: Historical Explorer (2010-2026 comparison)
    Tab 2: Team Itinerary Tracker
    Tab 3: 2026 What-If Scenario Simulator
    Tab 4: Random Forest Predictor

OWNER: Atharva Baikar (M5: Days 13-15)
RUN:   streamlit run app/streamlit_app.py
============================================================
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import os

# ----------------------------------------------------------
# PAGE CONFIG
# ----------------------------------------------------------
st.set_page_config(
    page_title="FIFA WC2026 Carbon Tracker",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
GOLD_DIR = os.path.join(PROJECT_ROOT, "data", "gold")
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")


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
# SIDEBAR
# ----------------------------------------------------------
st.sidebar.title("⚽ FIFA WC2026")
st.sidebar.markdown("**Carbon Footprint Tracker**")
st.sidebar.markdown("---")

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
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Historical Explorer",
    "🗺️ Venue & Team Map",
    "🔬 Spectator & Monte Carlo",
    "📈 Scenario Comparison",
])


# ============================================================
# TAB 1: Historical Explorer
# ============================================================
with tab1:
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
# TAB 2: Venue & Team Map
# ============================================================
with tab2:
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
# TAB 3: Spectator & Monte Carlo
# ============================================================
with tab3:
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
# TAB 4: Scenario Comparison
# ============================================================
with tab4:
    st.header("2026 Scenario Optimizer — What-If Analysis")
    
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
