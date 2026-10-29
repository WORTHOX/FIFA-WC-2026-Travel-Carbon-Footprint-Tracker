"""
============================================================
silver_to_gold.py — Kimball Star Schema Builder
============================================================
PURPOSE:
    Takes the Silver travel legs and builds the final Gold layer:
    - FactTravelLeg (main fact table with all distances & emissions)
    - FactTournamentSummary (tournament-level rollups)
    - DimVenue, DimTeam, DimDate, DimEmissionFactor (dimension tables)
    
    All tables are saved as Parquet AND registered inside DuckDB
    for fast SQL queries by Power BI and Streamlit.

OWNER: Aryan Dalvi (M2: Days 4-6)

INPUT:  data/silver/silver_team_travel_legs.parquet
OUTPUT: data/gold/*.parquet + data/gold/fifa_wc2026.duckdb
============================================================
"""

import pandas as pd
import duckdb
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
GOLD_DIR = os.path.join(PROJECT_ROOT, "data", "gold")
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")


def build_fact_travel_leg(silver_legs):
    """
    Build the main Fact table from Silver travel legs.
    This is the central table of our Star Schema.
    
    WHAT IS A STAR SCHEMA?
    It's a database design pattern invented by Ralph Kimball where:
    - ONE central "Fact" table holds the numbers (distances, emissions)
    - Multiple "Dimension" tables hold the descriptions (team names, venue details)
    - They connect through foreign keys (venue_id, team_code, date)
    
    It looks like a star when you draw the diagram — fact in the center,
    dimensions radiating outward.
    
    Parameters:
        silver_legs (DataFrame): Silver layer travel legs
    
    Returns:
        DataFrame: FactTravelLeg table
    """
    print("\n  Building FactTravelLeg...")
    
    fact = silver_legs.copy()
    
    # Add a date_key for joining with DimDate (format: YYYYMMDD integer)
    fact["match_date"] = pd.to_datetime(fact["match_date"])
    fact["date_key"] = fact["match_date"].dt.strftime("%Y%m%d").astype(int)
    
    # Select the final fact table columns
    fact_columns = [
        "leg_id", "tournament_year", "scenario_name",
        "team_code", "date_key",
        "origin_venue_id", "dest_venue_id",
        "origin_airport_iata", "dest_airport_iata",
        "stage", "group_name",
        "transport_mode", "haul_class",
        "stadium_distance_km", "airport_distance_km",
        "distance_km", "emission_factor",
        "team_co2e_kg", "travel_hours",
        "rest_days", "burden_ratio",
    ]
    
    # Keep only existing columns
    available = [c for c in fact_columns if c in fact.columns]
    fact = fact[available]
    
    print(f"    ✓ FactTravelLeg: {len(fact)} rows, {len(available)} columns")
    return fact


def build_dim_venue():
    """
    Build the DimVenue dimension table from our venue reference data.
    Each row = one unique stadium/venue.
    """
    print("\n  Building DimVenue...")
    
    venues = pd.read_csv(os.path.join(REFERENCE_DIR, "dim_worldcup_venues_2010_2026.csv"))
    
    dim_venue = venues[[
        "venue_id", "tournament_year", "stadium_name",
        "city_clean", "country", "regional_hub", "capacity",
        "venue_lat", "venue_lon",
        "airport_iata", "airport_lat", "airport_lon"
    ]].copy()
    
    print(f"    ✓ DimVenue: {len(dim_venue)} rows")
    return dim_venue


def build_dim_team(silver_legs):
    """
    Build the DimTeam dimension table from the teams in our data.
    Each row = one unique team.
    """
    print("\n  Building DimTeam...")
    
    # Get unique teams from the travel legs
    teams = silver_legs["team_code"].unique()
    
    # Create a simple team dimension
    dim_team = pd.DataFrame({
        "team_code": sorted(teams),
        "team_name": sorted(teams),  # Same as team_code for now
    })
    
    # Add a team_id
    dim_team["team_id"] = range(1, len(dim_team) + 1)
    
    print(f"    ✓ DimTeam: {len(dim_team)} rows (unique teams)")
    return dim_team


def build_dim_date(silver_legs):
    """
    Build the DimDate dimension table from match dates.
    Each row = one unique date with useful derived columns.
    """
    print("\n  Building DimDate...")
    
    # Get unique dates
    dates = pd.to_datetime(silver_legs["match_date"]).unique()
    dates = pd.Series(sorted(dates))
    
    dim_date = pd.DataFrame({
        "date_key": dates.dt.strftime("%Y%m%d").astype(int),
        "full_date": dates,
        "year": dates.dt.year,
        "month": dates.dt.month,
        "day": dates.dt.day,
        "day_of_week": dates.dt.day_name(),
        "week_of_year": dates.dt.isocalendar().week.values,
    })
    
    print(f"    ✓ DimDate: {len(dim_date)} rows (unique dates)")
    return dim_date


def build_dim_emission_factor():
    """
    Build the DimEmissionFactor dimension table.
    """
    print("\n  Building DimEmissionFactor...")
    
    factors = pd.read_csv(os.path.join(REFERENCE_DIR, "dim_emission_factors.csv"))
    
    # Add an ID column
    factors["factor_id"] = range(1, len(factors) + 1)
    
    print(f"    ✓ DimEmissionFactor: {len(factors)} rows")
    return factors


def build_fact_tournament_summary(fact_travel_leg):
    """
    Build a tournament-level summary fact table.
    Rolls up travel legs into per-tournament totals.
    """
    print("\n  Building FactTournamentSummary...")
    
    summary = fact_travel_leg.groupby(
        ["tournament_year", "scenario_name"]
    ).agg(
        total_legs=("leg_id", "count"),
        total_distance_km=("distance_km", "sum"),
        total_team_co2e_kg=("team_co2e_kg", "sum"),
        avg_distance_per_leg=("distance_km", "mean"),
        avg_rest_days=("rest_days", "mean"),
        max_burden_ratio=("burden_ratio", "max"),
        ground_legs=("transport_mode", lambda x: (x == "Ground_Coach").sum()),
        air_legs=("transport_mode", lambda x: (x == "Charter_Air").sum()),
    ).reset_index()
    
    # Convert kg to tonnes
    summary["total_team_co2e_t"] = (summary["total_team_co2e_kg"] / 1000).round(1)
    
    # Add spectator estimates from macro table
    macro = pd.read_csv(os.path.join(REFERENCE_DIR, "dim_tournament_macro.csv"))
    summary = summary.merge(
        macro[["tournament_year", "total_ticketed_attendance", "benchmark_total_tco2e"]],
        on="tournament_year",
        how="left"
    )
    
    print(f"    ✓ FactTournamentSummary: {len(summary)} rows")
    return summary


def register_in_duckdb(tables_dict, duckdb_path):
    """
    Register all Gold Parquet tables inside a DuckDB database
    so they can be queried with SQL.
    
    Parameters:
        tables_dict (dict): {table_name: DataFrame}
        duckdb_path (str): Path to the DuckDB file
    """
    print(f"\n  Registering tables in DuckDB: {duckdb_path}")
    
    # Connect to DuckDB (creates the file if it doesn't exist)
    con = duckdb.connect(duckdb_path)
    
    for table_name, df in tables_dict.items():
        # CREATE OR REPLACE ensures idempotency (no duplicates on re-run)
        con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM df")
        row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        print(f"    ✓ {table_name}: {row_count} rows registered")
    
    # Print all registered tables
    tables = con.execute("SHOW TABLES").fetchall()
    print(f"\n  Total tables in DuckDB: {len(tables)}")
    for t in tables:
        print(f"    - {t[0]}")
    
    con.close()


def run_silver_to_gold():
    """
    Main function: Build all Gold layer tables.
    """
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Silver → Gold Star Schema Builder                      ║")
    print("║  Owner: Aryan Dalvi | Step 4 of 8                       ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    os.makedirs(GOLD_DIR, exist_ok=True)
    
    # ----------------------------------------------------------
    # Load Silver data
    # ----------------------------------------------------------
    print("\n--- Loading Silver layer ---")
    silver_path = os.path.join(SILVER_DIR, "silver_team_travel_legs.parquet")
    
    if not os.path.exists(silver_path):
        print(f"  ✗ Silver layer not found: {silver_path}")
        print("  Run bronze_to_silver.py first.")
        return
    
    silver_legs = pd.read_parquet(silver_path)
    print(f"  ✓ Silver travel legs loaded: {len(silver_legs)} rows")
    
    # ----------------------------------------------------------
    # Build all tables
    # ----------------------------------------------------------
    print("\n--- Building Star Schema Tables ---")
    
    fact_travel_leg = build_fact_travel_leg(silver_legs)
    fact_tournament_summary = build_fact_tournament_summary(fact_travel_leg)
    dim_venue = build_dim_venue()
    dim_team = build_dim_team(silver_legs)
    dim_date = build_dim_date(silver_legs)
    dim_emission_factor = build_dim_emission_factor()
    
    # ----------------------------------------------------------
    # Save as Parquet files
    # ----------------------------------------------------------
    print("\n--- Saving Gold Parquet files ---")
    
    tables = {
        "FactTravelLeg": fact_travel_leg,
        "FactTournamentSummary": fact_tournament_summary,
        "DimVenue": dim_venue,
        "DimTeam": dim_team,
        "DimDate": dim_date,
        "DimEmissionFactor": dim_emission_factor,
    }
    
    for name, df in tables.items():
        path = os.path.join(GOLD_DIR, f"{name}.parquet")
        df.to_parquet(path, index=False)
        print(f"  ✓ Saved: {name}.parquet ({len(df)} rows)")
    
    # ----------------------------------------------------------
    # Register in DuckDB
    # ----------------------------------------------------------
    duckdb_path = os.path.join(GOLD_DIR, "fifa_wc2026.duckdb")
    register_in_duckdb(tables, duckdb_path)
    
    # ----------------------------------------------------------
    # Final Summary
    # ----------------------------------------------------------
    print("\n" + "=" * 60)
    print("  GOLD STAR SCHEMA BUILD COMPLETE ✓")
    print("=" * 60)
    print(f"  Parquet files: {len(tables)}")
    print(f"  DuckDB database: {duckdb_path}")
    print(f"  Total fact rows: {len(fact_travel_leg)}")
    print(f"  Total dimension rows: {len(dim_venue) + len(dim_team) + len(dim_date) + len(dim_emission_factor)}")
    print("=" * 60)


# ----------------------------------------------------------
# RUN
# ----------------------------------------------------------
if __name__ == "__main__":
    run_silver_to_gold()
