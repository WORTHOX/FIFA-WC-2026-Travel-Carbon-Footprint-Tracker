"""
============================================================
bronze_to_silver.py — The Heart of the Pipeline
============================================================
PURPOSE:
    This is the most important script in the project. It:
    1. Combines historical (2010-2022) and 2026 matches
    2. Unpivots matches into team-by-team appearances
    3. Uses LAG() to create origin→destination travel legs
    4. Calculates Haversine great-circle distance
    5. Applies the Hybrid Ground/Air Mode Switcher
    6. Computes CO2e emissions for each travel leg

OWNER: Aryan Dalvi (M2: Days 4-6)

INPUT:  data/bronze/*.parquet + data/reference/*.csv
OUTPUT: data/silver/silver_team_travel_legs.parquet
============================================================
"""

import pandas as pd
import numpy as np
import duckdb
import os
import math

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRONZE_DIR = os.path.join(PROJECT_ROOT, "data", "bronze")
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")

# ----------------------------------------------------------
# CONSTANTS (from config.yaml, but hardcoded for simplicity)
# ----------------------------------------------------------
EARTH_RADIUS_KM = 6371          # Mean radius of Earth
GROUND_THRESHOLD_KM = 150       # Below this → Ground Coach
SHORT_HAUL_MAX_KM = 1500        # Below this → Short-haul Air
MEDIUM_HAUL_MAX_KM = 3500       # Below this → Medium-haul Air
ROAD_TORTUOSITY = 1.20          # Road distance = Haversine × 1.20


# ============================================================
# HELPER FUNCTION 1: Haversine Distance
# ============================================================
def haversine(lat1, lon1, lat2, lon2):
    """
    Calculate the great-circle distance between two points
    on Earth using the Haversine formula.
    
    WHY NOT EUCLIDEAN?
    Euclidean distance (straight line) assumes a flat surface.
    Earth is a sphere, so over long distances (like Mexico City
    to Vancouver = 4000 km), flat-plane math gives errors of
    30-40%. Haversine accounts for Earth's curvature.
    
    THE FORMULA:
        a = sin²(Δlat/2) + cos(lat1) × cos(lat2) × sin²(Δlon/2)
        d = 2 × R × arcsin(√a)
    
    Parameters:
        lat1, lon1: Latitude and longitude of point 1 (in degrees)
        lat2, lon2: Latitude and longitude of point 2 (in degrees)
    
    Returns:
        float: Distance in kilometers
    """
    # Handle missing values
    if pd.isna(lat1) or pd.isna(lon1) or pd.isna(lat2) or pd.isna(lon2):
        return 0.0
    
    # Same point → zero distance
    if lat1 == lat2 and lon1 == lon2:
        return 0.0
    
    # Step 1: Convert degrees to radians (math functions use radians)
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    
    # Step 2: Apply the Haversine formula
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2)
    
    # Step 3: Calculate distance
    distance = 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))
    
    return round(distance, 2)


# ============================================================
# HELPER FUNCTION 2: Classify Transport Mode
# ============================================================
def classify_mode(stadium_distance_km, airport_distance_km, origin_iata, dest_iata):
    """
    Apply the Hybrid Ground/Air Mode Switcher rules.
    
    THE PROBLEM THIS SOLVES:
    In Qatar 2022, all stadiums share the same airport (DOH).
    If we only compute airport-to-airport distance, Qatar shows
    0 km of travel, which is obviously wrong. Teams still
    traveled between stadiums by bus.
    
    RULES:
    - Same venue (0 km)           → Same_Venue, no emissions
    - Under 150 km OR same IATA  → Ground_Coach (bus)
    - 150-1500 km                 → Short_Haul_Air
    - 1500-3500 km                → Medium_Haul_Air
    - Over 3500 km                → Long_Haul_Air
    
    Parameters:
        stadium_distance_km (float): Haversine between stadiums
        airport_distance_km (float): Haversine between airports
        origin_iata (str): Origin airport IATA code
        dest_iata (str): Destination airport IATA code
    
    Returns:
        tuple: (transport_mode, haul_class, effective_distance_km, emission_factor)
    """
    # DEFRA emission factors (kg CO2e per km for full team delegation)
    FACTORS = {
        "Same_Venue":       0.0,
        "Ground_Bus":       1.12,
        "Short_Haul_Air":   15.99,
        "Medium_Haul_Air":  19.59,
        "Long_Haul_Air":    37.01,
    }
    
    # Rule: Same venue → no travel needed
    if stadium_distance_km == 0:
        return "Same_Venue", "Same_Venue", 0.0, FACTORS["Same_Venue"]
    
    # Rule: Short distance OR same airport → Ground Coach (bus)
    if stadium_distance_km < GROUND_THRESHOLD_KM or origin_iata == dest_iata:
        effective_dist = stadium_distance_km * ROAD_TORTUOSITY  # Add 20% for road curves
        return "Ground_Coach", "Ground_Bus", round(effective_dist, 2), FACTORS["Ground_Bus"]
    
    # Rule: Flights — use airport-to-airport distance
    if airport_distance_km < SHORT_HAUL_MAX_KM:
        return "Charter_Air", "Short_Haul_Air", airport_distance_km, FACTORS["Short_Haul_Air"]
    elif airport_distance_km < MEDIUM_HAUL_MAX_KM:
        return "Charter_Air", "Medium_Haul_Air", airport_distance_km, FACTORS["Medium_Haul_Air"]
    else:
        return "Charter_Air", "Long_Haul_Air", airport_distance_km, FACTORS["Long_Haul_Air"]


# ============================================================
# MAIN PIPELINE
# ============================================================
def run_bronze_to_silver():
    """
    Main function: Transform Bronze data into Silver travel legs.
    """
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Bronze → Silver Transformation                         ║")
    print("║  LAG() Window + Haversine + Hybrid Mode Switcher        ║")
    print("║  Owner: Aryan Dalvi | Step 3 of 8                       ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    os.makedirs(SILVER_DIR, exist_ok=True)
    
    # ===========================================================
    # STEP 1: Load all Bronze match data
    # ===========================================================
    print("\n--- STEP 1: Loading Bronze match data ---")
    
    # Load historical enriched matches (2010-2022)
    hist_path = os.path.join(BRONZE_DIR, "historical_wc_matches_enriched.parquet")
    if os.path.exists(hist_path):
        historical = pd.read_parquet(hist_path)
        print(f"  ✓ Historical matches (2010-2022): {len(historical)} rows")
    else:
        print(f"  ⚠ Historical matches not found. Run stage_group_enricher.py first.")
        historical = pd.DataFrame()
    
    # Load 2026 schedule
    schedule_path = os.path.join(BRONZE_DIR, "fifa_2026_schedule.parquet")
    if os.path.exists(schedule_path):
        schedule_2026 = pd.read_parquet(schedule_path)
        print(f"  ✓ 2026 schedule: {len(schedule_2026)} rows")
    else:
        print(f"  ⚠ 2026 schedule not found. Using placeholder.")
        schedule_2026 = pd.DataFrame()
    
    # Combine into one unified match table
    if len(historical) > 0 and len(schedule_2026) > 0:
        all_matches = pd.concat([historical, schedule_2026], ignore_index=True)
    elif len(historical) > 0:
        all_matches = historical
    else:
        print("  ✗ No match data available. Cannot proceed.")
        return
    
    print(f"  Total combined matches: {len(all_matches)}")
    
    # ===========================================================
    # STEP 2: Load venue lookup table (for coordinates)
    # ===========================================================
    print("\n--- STEP 2: Loading venue lookup table ---")
    
    venues = pd.read_csv(os.path.join(REFERENCE_DIR, "dim_worldcup_venues_2010_2026.csv"))
    print(f"  ✓ Venues loaded: {len(venues)} rows")
    
    # Create lookup dictionaries for fast access
    # Key = (tournament_year, city_name) → venue row
    venue_lookup = {}
    for _, v in venues.iterrows():
        key = (v["tournament_year"], v["kaggle_city_name"])
        venue_lookup[key] = v
    
    # ===========================================================
    # STEP 3: Map each match to its venue coordinates
    # ===========================================================
    print("\n--- STEP 3: Mapping matches to venue coordinates ---")
    
    def find_venue(row):
        """Find the venue info for a match based on year and city."""
        year = row["tournament_year"]
        city = row.get("city", "")
        
        # Try exact match first
        key = (year, city)
        if key in venue_lookup:
            v = venue_lookup[key]
            return pd.Series({
                "venue_id": v["venue_id"],
                "venue_lat": v["venue_lat"],
                "venue_lon": v["venue_lon"],
                "airport_iata": v["airport_iata"],
                "airport_lat": v["airport_lat"],
                "airport_lon": v["airport_lon"],
            })
        
        # If no match found, return NaN (we'll handle these later)
        return pd.Series({
            "venue_id": None, "venue_lat": None, "venue_lon": None,
            "airport_iata": None, "airport_lat": None, "airport_lon": None,
        })
    
    venue_info = all_matches.apply(find_venue, axis=1)
    all_matches = pd.concat([all_matches, venue_info], axis=1)
    
    matched = all_matches["venue_id"].notna().sum()
    print(f"  ✓ Venue matches: {matched}/{len(all_matches)} ({matched/len(all_matches)*100:.1f}%)")
    
    # ===========================================================
    # STEP 4: Unpivot matches into team appearances
    # ===========================================================
    print("\n--- STEP 4: Unpivoting into team appearances ---")
    
    # Each match has 2 teams. We create one row per team per match.
    # Home team appearance
    home = all_matches.copy()
    home["team_code"] = home["home_team"]
    home["is_home"] = True
    
    # Away team appearance
    away = all_matches.copy()
    away["team_code"] = away["away_team"]
    away["is_home"] = False
    
    # Stack them together
    appearances = pd.concat([home, away], ignore_index=True)
    appearances = appearances.sort_values(
        ["tournament_year", "team_code", "match_date"]
    ).reset_index(drop=True)
    
    print(f"  ✓ Team appearances: {len(appearances)} rows")
    print(f"    (Should be ~720 = 360 matches × 2 teams each)")
    
    # ===========================================================
    # STEP 5: Apply LAG() to create origin→destination pairs
    # ===========================================================
    print("\n--- STEP 5: Applying LAG() for travel legs ---")
    
    # For each team within each tournament year, look at the PREVIOUS match
    # to find where they traveled FROM (origin).
    #
    # CRITICAL RULE: Partition by (tournament_year, team_code)
    # so a team's last match in 2018 doesn't connect to their
    # first match in 2022!
    
    # Sort by tournament_year, team, then match_date
    appearances = appearances.sort_values(
        ["tournament_year", "team_code", "match_date"]
    ).reset_index(drop=True)
    
    # Create LAG columns using groupby + shift
    # shift(1) looks at the PREVIOUS row within each group
    group_cols = ["tournament_year", "team_code"]
    
    appearances["origin_venue_id"] = appearances.groupby(group_cols)["venue_id"].shift(1)
    appearances["origin_venue_lat"] = appearances.groupby(group_cols)["venue_lat"].shift(1)
    appearances["origin_venue_lon"] = appearances.groupby(group_cols)["venue_lon"].shift(1)
    appearances["origin_airport_iata"] = appearances.groupby(group_cols)["airport_iata"].shift(1)
    appearances["origin_airport_lat"] = appearances.groupby(group_cols)["airport_lat"].shift(1)
    appearances["origin_airport_lon"] = appearances.groupby(group_cols)["airport_lon"].shift(1)
    appearances["prev_match_date"] = appearances.groupby(group_cols)["match_date"].shift(1)
    
    # Rename current venue columns for clarity
    appearances = appearances.rename(columns={
        "venue_id": "dest_venue_id",
        "venue_lat": "dest_venue_lat",
        "venue_lon": "dest_venue_lon",
        "airport_iata": "dest_airport_iata",
        "airport_lat": "dest_airport_lat",
        "airport_lon": "dest_airport_lon",
    })
    
    # Drop the FIRST match of each team (no origin = no travel leg)
    travel_legs = appearances[appearances["origin_venue_id"].notna()].copy()
    
    print(f"  ✓ Travel legs created: {len(travel_legs)} rows")
    print(f"    (Expected: ~544 = 384 historical + 160 for 2026)")
    
    # ===========================================================
    # STEP 6: Calculate rest days between matches
    # ===========================================================
    print("\n--- STEP 6: Calculating rest days ---")
    
    travel_legs["match_date"] = pd.to_datetime(travel_legs["match_date"])
    travel_legs["prev_match_date"] = pd.to_datetime(travel_legs["prev_match_date"])
    travel_legs["rest_days"] = (travel_legs["match_date"] - travel_legs["prev_match_date"]).dt.days
    
    avg_rest = travel_legs["rest_days"].mean()
    print(f"  ✓ Average rest days between matches: {avg_rest:.1f}")
    
    # ===========================================================
    # STEP 7: Calculate Haversine distances
    # ===========================================================
    print("\n--- STEP 7: Calculating Haversine distances ---")
    
    # Stadium-to-stadium distance
    travel_legs["stadium_distance_km"] = travel_legs.apply(
        lambda row: haversine(
            row["origin_venue_lat"], row["origin_venue_lon"],
            row["dest_venue_lat"], row["dest_venue_lon"]
        ), axis=1
    )
    
    # Airport-to-airport distance
    travel_legs["airport_distance_km"] = travel_legs.apply(
        lambda row: haversine(
            row["origin_airport_lat"], row["origin_airport_lon"],
            row["dest_airport_lat"], row["dest_airport_lon"]
        ), axis=1
    )
    
    avg_dist = travel_legs["stadium_distance_km"].mean()
    max_dist = travel_legs["stadium_distance_km"].max()
    print(f"  ✓ Average stadium distance: {avg_dist:.0f} km")
    print(f"  ✓ Max stadium distance: {max_dist:.0f} km")
    
    # ===========================================================
    # STEP 8: Apply Hybrid Mode Switcher
    # ===========================================================
    print("\n--- STEP 8: Applying Hybrid Ground/Air Mode Switcher ---")
    
    # Apply the mode classification to each travel leg
    mode_results = travel_legs.apply(
        lambda row: classify_mode(
            row["stadium_distance_km"],
            row["airport_distance_km"],
            row["origin_airport_iata"],
            row["dest_airport_iata"]
        ), axis=1
    )
    
    # Unpack the tuple results into separate columns
    travel_legs["transport_mode"] = [r[0] for r in mode_results]
    travel_legs["haul_class"] = [r[1] for r in mode_results]
    travel_legs["distance_km"] = [r[2] for r in mode_results]
    travel_legs["emission_factor"] = [r[3] for r in mode_results]
    
    # Print mode distribution
    mode_counts = travel_legs["haul_class"].value_counts()
    print("  Mode distribution:")
    for mode, count in mode_counts.items():
        print(f"    {mode}: {count} legs")
    
    # ===========================================================
    # STEP 9: Calculate CO2e emissions
    # ===========================================================
    print("\n--- STEP 9: Calculating CO2e emissions ---")
    
    # Team Leg CO2e (kg) = effective_distance × emission_factor
    travel_legs["team_co2e_kg"] = (
        travel_legs["distance_km"] * travel_legs["emission_factor"]
    ).round(2)
    
    # Travel time estimate
    travel_legs["travel_hours"] = travel_legs.apply(
        lambda row: (
            row["distance_km"] / 80  # 80 km/h for bus
            if row["transport_mode"] == "Ground_Coach"
            else row["distance_km"] / 800 + 0.75  # 800 km/h + 45 min airport time
        ) if row["distance_km"] > 0 else 0,
        axis=1
    ).round(2)
    
    # Burden ratio = distance / max(rest_days, 1)
    travel_legs["burden_ratio"] = (
        travel_legs["distance_km"] / travel_legs["rest_days"].clip(lower=1)
    ).round(2)
    
    # Add scenario name (baseline for now)
    travel_legs["scenario_name"] = "Official"
    
    # Add leg_id
    travel_legs["leg_id"] = range(1, len(travel_legs) + 1)
    
    total_co2e_t = travel_legs["team_co2e_kg"].sum() / 1000
    print(f"  ✓ Total team travel CO2e: {total_co2e_t:,.1f} tonnes")
    
    # ===========================================================
    # STEP 10: Select final columns and save
    # ===========================================================
    print("\n--- STEP 10: Saving Silver layer ---")
    
    output_columns = [
        "leg_id", "tournament_year", "scenario_name",
        "team_code", "match_date", "prev_match_date",
        "stage", "group_name",
        "origin_venue_id", "dest_venue_id",
        "origin_airport_iata", "dest_airport_iata",
        "transport_mode", "haul_class",
        "stadium_distance_km", "airport_distance_km",
        "distance_km", "emission_factor",
        "team_co2e_kg", "travel_hours",
        "rest_days", "burden_ratio",
    ]
    
    # Keep only columns that exist (some may be missing if data is incomplete)
    available_cols = [c for c in output_columns if c in travel_legs.columns]
    silver_output = travel_legs[available_cols].copy()
    
    # Save as Parquet
    output_path = os.path.join(SILVER_DIR, "silver_team_travel_legs.parquet")
    silver_output.to_parquet(output_path, index=False)
    
    print(f"  ✓ Silver layer saved: {output_path}")
    print(f"  ✓ Total travel legs: {len(silver_output)}")
    
    # Print summary by tournament year
    print("\n  Summary by Tournament:")
    summary = silver_output.groupby("tournament_year").agg(
        legs=("leg_id", "count"),
        total_km=("distance_km", "sum"),
        total_co2e_kg=("team_co2e_kg", "sum"),
        avg_rest=("rest_days", "mean"),
    ).round(1)
    
    print(f"  {'Year':<6} {'Legs':<6} {'Total km':>12} {'CO2e (tonnes)':>14} {'Avg Rest':>10}")
    print("  " + "-" * 48)
    for year, row in summary.iterrows():
        print(f"  {year:<6} {row['legs']:<6} {row['total_km']:>12,.0f} {row['total_co2e_kg']/1000:>14,.1f} {row['avg_rest']:>10.1f}")
    
    print("\n" + "=" * 60)
    print("  BRONZE → SILVER TRANSFORMATION COMPLETE ✓")
    print("=" * 60)
    
    return silver_output


# ----------------------------------------------------------
# RUN
# ----------------------------------------------------------
if __name__ == "__main__":
    result = run_bronze_to_silver()
