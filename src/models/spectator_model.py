"""
============================================================
spectator_model.py — 6M Spectator Travel Emission Model
============================================================
PURPOSE:
    Team travel is only ~12% of World Cup emissions. The other
    87.8% comes from SPECTATORS flying to matches. This script
    models that missing piece.

    It divides 6 million 2026 spectators into 3 segments:
    1. International Fans (35%) — long-haul flights to USA/CAN/MEX
    2. Domestic Air Fans (52%) — shorter flights within host countries
    3. Domestic Ground Fans (13%) — drive or take bus/rail

    Then runs Monte Carlo simulation (10,000 iterations) to
    quantify uncertainty in the estimates.

OWNER: Sumit Prasad & Atharva Baikar (M3.5: Days 8-10)

INPUT:  data/reference/dim_tournament_macro.csv
        data/reference/dim_emission_factors.csv
OUTPUT: data/silver/silver_spectator_emissions.parquet
============================================================
"""

import pandas as pd
import numpy as np
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")

# ----------------------------------------------------------
# 2026 SPECTATOR PARAMETERS
# ----------------------------------------------------------
TOTAL_SPECTATORS_2026 = 6_000_000   # FIFA capacity estimate

# How spectators split into 3 travel categories
INTERNATIONAL_FAN_PCT = 0.35         # 35% fly in from overseas
DOMESTIC_AIR_FAN_PCT = 0.52          # 52% fly within USA/CAN/MEX
DOMESTIC_GROUND_FAN_PCT = 0.13       # 13% drive or take bus/rail

# Average one-way travel distance per segment (km)
AVG_INTL_DISTANCE_KM = 8500         # e.g., Europe/Asia → USA
AVG_DOMESTIC_AIR_KM = 2200          # e.g., NY → Houston
AVG_GROUND_KM = 350                 # e.g., Philadelphia → NYC

# Emission factors per passenger-km (from DEFRA 2025)
INTL_AIR_FACTOR = 0.246             # Long-haul economy kg CO2e/pkm
DOMESTIC_AIR_FACTOR = 0.156         # Short-haul economy kg CO2e/pkm
GROUND_FACTOR = 0.171               # Average car kg CO2e/vkm (1.6 occupancy)

# Each spectator makes a ROUND TRIP (to + from the tournament)
ROUND_TRIP_MULTIPLIER = 2


def calculate_spectator_emissions():
    """
    Calculate estimated spectator emissions for each 2026 segment.
    
    FORMULA:
        Segment CO2e = Spectators × Avg_Distance × Factor × 2 (round trip)
    
    Returns:
        DataFrame with one row per spectator segment
    """
    print("\n--- Calculating Spectator Travel Emissions ---")
    
    segments = []
    
    # --- Segment 1: International Air Fans ---
    intl_count = int(TOTAL_SPECTATORS_2026 * INTERNATIONAL_FAN_PCT)
    intl_co2e_kg = intl_count * AVG_INTL_DISTANCE_KM * INTL_AIR_FACTOR * ROUND_TRIP_MULTIPLIER
    segments.append({
        "segment": "International Air",
        "spectator_count": intl_count,
        "fan_pct": INTERNATIONAL_FAN_PCT,
        "avg_distance_km": AVG_INTL_DISTANCE_KM,
        "emission_factor_pkm": INTL_AIR_FACTOR,
        "total_co2e_kg": intl_co2e_kg,
        "total_co2e_tonnes": intl_co2e_kg / 1000,
    })
    print(f"  International Air: {intl_count:,} fans × {AVG_INTL_DISTANCE_KM:,} km = {intl_co2e_kg/1e9:.2f} Mt CO2e")
    
    # --- Segment 2: Domestic Air Fans ---
    dom_air_count = int(TOTAL_SPECTATORS_2026 * DOMESTIC_AIR_FAN_PCT)
    dom_air_co2e_kg = dom_air_count * AVG_DOMESTIC_AIR_KM * DOMESTIC_AIR_FACTOR * ROUND_TRIP_MULTIPLIER
    segments.append({
        "segment": "Domestic Air",
        "spectator_count": dom_air_count,
        "fan_pct": DOMESTIC_AIR_FAN_PCT,
        "avg_distance_km": AVG_DOMESTIC_AIR_KM,
        "emission_factor_pkm": DOMESTIC_AIR_FACTOR,
        "total_co2e_kg": dom_air_co2e_kg,
        "total_co2e_tonnes": dom_air_co2e_kg / 1000,
    })
    print(f"  Domestic Air:      {dom_air_count:,} fans × {AVG_DOMESTIC_AIR_KM:,} km = {dom_air_co2e_kg/1e9:.2f} Mt CO2e")
    
    # --- Segment 3: Ground/Rail Fans ---
    ground_count = int(TOTAL_SPECTATORS_2026 * DOMESTIC_GROUND_FAN_PCT)
    ground_co2e_kg = ground_count * AVG_GROUND_KM * GROUND_FACTOR * ROUND_TRIP_MULTIPLIER
    segments.append({
        "segment": "Ground/Rail",
        "spectator_count": ground_count,
        "fan_pct": DOMESTIC_GROUND_FAN_PCT,
        "avg_distance_km": AVG_GROUND_KM,
        "emission_factor_pkm": GROUND_FACTOR,
        "total_co2e_kg": ground_co2e_kg,
        "total_co2e_tonnes": ground_co2e_kg / 1000,
    })
    print(f"  Ground/Rail:       {ground_count:,} fans × {AVG_GROUND_KM:,} km = {ground_co2e_kg/1e9:.4f} Mt CO2e")
    
    df = pd.DataFrame(segments)
    
    total_mt = df["total_co2e_tonnes"].sum() / 1e6
    print(f"\n  TOTAL Spectator Emissions: {total_mt:.2f} Mt CO2e")
    
    return df


def monte_carlo_simulation(n_iterations=10000):
    """
    Run Monte Carlo to quantify uncertainty in spectator estimates.
    
    WHY MONTE CARLO?
    We don't know EXACTLY how many international vs domestic fans
    will attend. Our percentages (35%/52%/13%) are estimates.
    Monte Carlo lets us explore "what if these numbers are slightly
    different?" by randomly sampling within reasonable ranges.
    
    HOW IT WORKS:
    1. Define a range for each uncertain parameter
    2. Randomly sample from those ranges 10,000 times
    3. Calculate total emissions for each sample
    4. Report the mean, median, and 95% confidence interval
    
    Parameters:
        n_iterations (int): Number of random simulations
    
    Returns:
        numpy array of total emission values (one per iteration)
    """
    print(f"\n--- Monte Carlo Simulation ({n_iterations:,} iterations) ---")
    
    # Set random seed for reproducibility
    np.random.seed(42)
    
    # Store results
    total_emissions = np.zeros(n_iterations)
    
    for i in range(n_iterations):
        # --- Sample uncertain parameters from distributions ---
        
        # International fan percentage: 30-40% (uniform)
        intl_pct = np.random.uniform(0.30, 0.40)
        
        # Domestic air fan percentage: 45-58% (uniform)
        dom_air_pct = np.random.uniform(0.45, 0.58)
        
        # Ground fan percentage = remainder
        ground_pct = 1.0 - intl_pct - dom_air_pct
        if ground_pct < 0:
            ground_pct = 0.05
            dom_air_pct = 1.0 - intl_pct - ground_pct
        
        # Total attendance: 5.5M to 6.5M (normal distribution)
        total_fans = np.random.normal(6_000_000, 300_000)
        total_fans = max(total_fans, 4_000_000)  # Floor at 4M
        
        # Average distances: vary by ±20% (triangular distribution)
        intl_dist = np.random.triangular(6800, 8500, 10200)
        dom_air_dist = np.random.triangular(1760, 2200, 2640)
        ground_dist = np.random.triangular(280, 350, 420)
        
        # Calculate emissions for this iteration
        intl_co2e = total_fans * intl_pct * intl_dist * INTL_AIR_FACTOR * 2
        dom_co2e = total_fans * dom_air_pct * dom_air_dist * DOMESTIC_AIR_FACTOR * 2
        ground_co2e = total_fans * ground_pct * ground_dist * GROUND_FACTOR * 2
        
        total_emissions[i] = (intl_co2e + dom_co2e + ground_co2e) / 1e9  # Convert to Mt
    
    # --- Report Results ---
    mean_mt = np.mean(total_emissions)
    median_mt = np.median(total_emissions)
    ci_lower = np.percentile(total_emissions, 2.5)
    ci_upper = np.percentile(total_emissions, 97.5)
    std_mt = np.std(total_emissions)
    
    print(f"\n  Results (in Mt CO2e):")
    print(f"  Mean:   {mean_mt:.2f} Mt")
    print(f"  Median: {median_mt:.2f} Mt")
    print(f"  Std:    {std_mt:.2f} Mt")
    print(f"  95% CI: [{ci_lower:.2f}, {ci_upper:.2f}] Mt")
    print(f"  Min:    {np.min(total_emissions):.2f} Mt")
    print(f"  Max:    {np.max(total_emissions):.2f} Mt")
    
    return total_emissions


def run_spectator_model():
    """Main function: run spectator model and Monte Carlo."""
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Spectator Travel Emission Model & Monte Carlo          ║")
    print("║  Owner: Sumit & Atharva | Step 6 of 8                   ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    os.makedirs(SILVER_DIR, exist_ok=True)
    
    # Step 1: Calculate point estimate
    segment_df = calculate_spectator_emissions()
    
    # Step 2: Run Monte Carlo
    mc_results = monte_carlo_simulation(n_iterations=10000)
    
    # Step 3: Save results
    segment_path = os.path.join(SILVER_DIR, "silver_spectator_emissions.parquet")
    segment_df.to_parquet(segment_path, index=False)
    
    mc_df = pd.DataFrame({"total_spectator_co2e_mt": mc_results})
    mc_path = os.path.join(SILVER_DIR, "silver_monte_carlo_results.parquet")
    mc_df.to_parquet(mc_path, index=False)
    
    print(f"\n  ✓ Spectator emissions saved: {segment_path}")
    print(f"  ✓ Monte Carlo results saved: {mc_path}")
    
    print("\n" + "=" * 60)
    print("  SPECTATOR MODEL COMPLETE ✓")
    print("=" * 60)


if __name__ == "__main__":
    run_spectator_model()
