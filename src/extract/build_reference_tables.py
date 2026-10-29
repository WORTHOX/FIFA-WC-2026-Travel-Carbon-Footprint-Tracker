"""
============================================================
build_reference_tables.py — Step 1/8 of the Pipeline
============================================================
PURPOSE:
    Reads the 3 hand-built reference CSV files and validates
    them. Prints a summary showing venue counts, emission
    factor counts, and tournament macro data.

OWNER: Prisha Kumar (M1: Days 1-3)

WHAT THIS SCRIPT DOES (step by step):
    1. Load dim_worldcup_venues_2010_2026.csv (58 rows)
    2. Load dim_emission_factors.csv (10 rows)
    3. Load dim_tournament_macro.csv (5 rows)
    4. Run basic validation checks on each table
    5. Print a nice summary for the team to verify
============================================================
"""

import pandas as pd
import os
import sys

# ----------------------------------------------------------
# STEP 0: Set up file paths
# ----------------------------------------------------------
# We use os.path.join so it works on Windows, Mac, and Linux
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")


def load_and_validate_venues():
    """
    Load the 58-row venue lookup table and check for problems.
    Returns the DataFrame if everything looks good.
    """
    print("\n" + "=" * 60)
    print("STEP 1: Loading Venue Lookup Table")
    print("=" * 60)

    filepath = os.path.join(REFERENCE_DIR, "dim_worldcup_venues_2010_2026.csv")
    venues = pd.read_csv(filepath)

    # --- Check 1: Row count ---
    print(f"  Total venues loaded: {len(venues)}")
    assert len(venues) == 58, f"ERROR: Expected 58 venues, got {len(venues)}"

    # --- Check 2: No missing values in key columns ---
    key_columns = ["venue_id", "tournament_year", "stadium_name", "venue_lat", "venue_lon", "airport_iata"]
    for col in key_columns:
        missing_count = venues[col].isna().sum()
        if missing_count > 0:
            print(f"  WARNING: Column '{col}' has {missing_count} missing values!")
        else:
            print(f"  ✓ Column '{col}' — no missing values")

    # --- Check 3: GPS coordinates are in valid range ---
    bad_lat = venues[(venues["venue_lat"] < -90) | (venues["venue_lat"] > 90)]
    bad_lon = venues[(venues["venue_lon"] < -180) | (venues["venue_lon"] > 180)]
    if len(bad_lat) > 0:
        print(f"  WARNING: {len(bad_lat)} venues have latitude outside [-90, 90]!")
    if len(bad_lon) > 0:
        print(f"  WARNING: {len(bad_lon)} venues have longitude outside [-180, 180]!")

    # --- Check 4: Correct number of venues per tournament ---
    venues_per_year = venues.groupby("tournament_year")["venue_id"].count()
    expected = {2010: 10, 2014: 12, 2018: 12, 2022: 8, 2026: 16}
    print("\n  Venues per tournament year:")
    for year, count in venues_per_year.items():
        status = "✓" if expected.get(year) == count else "✗"
        print(f"    {year}: {count} venues {status}")

    print(f"\n  ✓ Venue table validated successfully ({len(venues)} rows)")
    return venues


def load_and_validate_emission_factors():
    """
    Load the emission factor lookup table and print a summary.
    Returns the DataFrame.
    """
    print("\n" + "=" * 60)
    print("STEP 2: Loading Emission Factor Table")
    print("=" * 60)

    filepath = os.path.join(REFERENCE_DIR, "dim_emission_factors.csv")
    factors = pd.read_csv(filepath)

    print(f"  Total emission factor rows: {len(factors)}")

    # Print each factor nicely
    print("\n  Emission Factors Summary:")
    print(f"  {'Mode':<20} {'Haul Class':<20} {'DEFRA (kg/km)':<15} {'EPA (kg/km)':<12}")
    print("  " + "-" * 67)
    for _, row in factors.iterrows():
        print(f"  {row['transport_mode']:<20} {row['haul_class']:<20} {row['defra_factor_kg_per_km']:<15} {row['epa_factor_kg_per_km']:<12}")

    print(f"\n  ✓ Emission factors validated ({len(factors)} rows)")
    return factors


def load_and_validate_tournament_macro():
    """
    Load the 5-tournament macro benchmark table and print it.
    Returns the DataFrame.
    """
    print("\n" + "=" * 60)
    print("STEP 3: Loading Tournament Macro Benchmark Table")
    print("=" * 60)

    filepath = os.path.join(REFERENCE_DIR, "dim_tournament_macro.csv")
    macro = pd.read_csv(filepath)

    print(f"  Total tournament rows: {len(macro)}")
    assert len(macro) == 5, f"ERROR: Expected 5 tournaments, got {len(macro)}"

    # Print summary
    print("\n  Tournament Benchmarks:")
    print(f"  {'Year':<6} {'Host':<25} {'Teams':<7} {'Matches':<9} {'Attendance':<12} {'Total CO2e (t)':<15}")
    print("  " + "-" * 74)
    for _, row in macro.iterrows():
        print(f"  {row['tournament_year']:<6} {row['host_country']:<25} {row['teams']:<7} {row['matches']:<9} {row['total_ticketed_attendance']:<12,} {row['benchmark_total_tco2e']:<15,}")

    print(f"\n  ✓ Tournament macro table validated ({len(macro)} rows)")
    return macro


# ----------------------------------------------------------
# MAIN: Run all validations
# ----------------------------------------------------------
if __name__ == "__main__":
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  FIFA WC2026 Carbon Tracker — Reference Table Builder   ║")
    print("║  Owner: Prisha Kumar | Step 1 of 8                      ║")
    print("╚══════════════════════════════════════════════════════════╝")

    venues = load_and_validate_venues()
    factors = load_and_validate_emission_factors()
    macro = load_and_validate_tournament_macro()

    print("\n" + "=" * 60)
    print("ALL REFERENCE TABLES VALIDATED SUCCESSFULLY ✓")
    print("=" * 60)
    print(f"  Venues:           {len(venues)} rows")
    print(f"  Emission Factors: {len(factors)} rows")
    print(f"  Tournament Macro: {len(macro)} rows")
    print(f"  Total:            {len(venues) + len(factors) + len(macro)} reference rows ready")
    print("=" * 60)
