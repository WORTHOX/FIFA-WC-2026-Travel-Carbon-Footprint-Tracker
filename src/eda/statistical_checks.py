"""
============================================================
statistical_checks.py — Longitudinal EDA (2010-2026)
============================================================
PURPOSE:
    Answers the 6 EDA questions from the project slides using
    statistical tests across all 5 World Cup tournaments.

    Q1: How are distances distributed? (Shapiro-Wilk)
    Q2: Which routes carry most CO2e? (Ranked analysis)
    Q3: How do host nations differ? (Kruskal-Wallis)
    Q4: Does venue count drive distance? (Spearman/Pearson)
    Q5: Which teams are travel outliers? (Tukey IQR Fence)
    Q6: How much CO2e do scenarios save? (Scenario comparison)

OWNER: Sumit Prasad (M3: Days 7-9)

INPUT:  data/silver/silver_team_travel_legs.parquet
        data/gold/FactTravelLeg.parquet
OUTPUT: Prints all statistical results + saves summary CSV
============================================================
"""

import pandas as pd
import numpy as np
from scipy import stats
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
GOLD_DIR = os.path.join(PROJECT_ROOT, "data", "gold")


def load_data():
    """Load Silver travel legs for analysis."""
    path = os.path.join(SILVER_DIR, "silver_team_travel_legs.parquet")
    if not os.path.exists(path):
        print(f"  ⚠ Silver data not found: {path}")
        print("  Run bronze_to_silver.py first.")
        return None
    df = pd.read_parquet(path)
    print(f"  ✓ Loaded {len(df)} travel legs")
    return df


# ============================================================
# Q1: How are travel distances distributed? (Univariate)
# ============================================================
def q1_distance_distribution(legs):
    """
    Test: Are travel distances normally distributed?
    Tool: Shapiro-Wilk test (p < 0.05 = NOT normal)
    
    WHY SHAPIRO-WILK?
    Many statistical tests (like t-test) assume data is normally
    distributed. If it's not (which we expect for travel data,
    because some teams travel a LOT more), we need to use
    non-parametric tests instead (like Kruskal-Wallis in Q3).
    """
    print("\n" + "=" * 60)
    print("Q1: Travel Distance Distribution (Shapiro-Wilk Test)")
    print("=" * 60)
    
    # Calculate total travel distance per team per tournament
    team_totals = legs.groupby(
        ["tournament_year", "team_code"]
    )["distance_km"].sum().reset_index()
    
    # Run Shapiro-Wilk test for each tournament year
    print(f"\n  {'Year':<6} {'N teams':<10} {'Mean (km)':<12} {'Median (km)':<13} {'W-stat':<10} {'p-value':<12} {'Normal?':<8}")
    print("  " + "-" * 71)
    
    for year in sorted(team_totals["tournament_year"].unique()):
        year_data = team_totals[team_totals["tournament_year"] == year]["distance_km"]
        
        # Shapiro-Wilk test
        if len(year_data) >= 3:  # Need at least 3 samples
            w_stat, p_value = stats.shapiro(year_data)
        else:
            w_stat, p_value = 0, 0
        
        is_normal = "Yes" if p_value > 0.05 else "No"
        
        print(f"  {year:<6} {len(year_data):<10} {year_data.mean():<12,.0f} {year_data.median():<13,.0f} {w_stat:<10.4f} {p_value:<12.6f} {is_normal:<8}")
    
    print("\n  INTERPRETATION: If p < 0.05, the distribution is NOT normal")
    print("  (right-skewed), so we must use non-parametric tests for comparisons.")


# ============================================================
# Q2: Which routes carry the most CO2e? (Univariate)
# ============================================================
def q2_top_routes(legs):
    """
    Rank the top 15 highest-emission city/route pairs.
    """
    print("\n" + "=" * 60)
    print("Q2: Top 15 Highest-Emission Routes")
    print("=" * 60)
    
    # Create route label
    route_data = legs.copy()
    route_data["route"] = route_data["origin_venue_id"] + " → " + route_data["dest_venue_id"]
    
    # Sum CO2e by route
    route_totals = route_data.groupby(
        ["tournament_year", "route"]
    ).agg(
        total_co2e_kg=("team_co2e_kg", "sum"),
        leg_count=("leg_id", "count"),
        avg_distance_km=("distance_km", "mean"),
    ).reset_index().sort_values("total_co2e_kg", ascending=False)
    
    # Show top 15
    print(f"\n  {'Rank':<5} {'Year':<6} {'Route':<30} {'CO2e (kg)':<12} {'Trips':<6} {'Avg km':<10}")
    print("  " + "-" * 69)
    for i, (_, row) in enumerate(route_totals.head(15).iterrows(), 1):
        print(f"  {i:<5} {row['tournament_year']:<6} {row['route']:<30} {row['total_co2e_kg']:<12,.0f} {row['leg_count']:<6} {row['avg_distance_km']:<10,.0f}")


# ============================================================
# Q3: How do host nations differ? (Bivariate)
# ============================================================
def q3_cross_era_test(legs):
    """
    Test: Does the host geography significantly alter team travel?
    Tool: Kruskal-Wallis H-test (non-parametric ANOVA alternative)
    
    WHY KRUSKAL-WALLIS?
    We proved in Q1 that distances are NOT normally distributed.
    The standard ANOVA test assumes normality, so we use its
    non-parametric cousin: Kruskal-Wallis. It tests whether
    the MEDIANS of multiple groups are significantly different.
    """
    print("\n" + "=" * 60)
    print("Q3: Cross-Era Host Nation Comparison (Kruskal-Wallis)")
    print("=" * 60)
    
    team_totals = legs.groupby(
        ["tournament_year", "team_code"]
    )["distance_km"].sum().reset_index()
    
    # Create groups: one list of distances per tournament year
    groups = []
    years = sorted(team_totals["tournament_year"].unique())
    for year in years:
        year_distances = team_totals[team_totals["tournament_year"] == year]["distance_km"].values
        groups.append(year_distances)
        print(f"  {year}: {len(year_distances)} teams, median = {np.median(year_distances):,.0f} km")
    
    # Run Kruskal-Wallis test
    if len(groups) >= 2:
        h_stat, p_value = stats.kruskal(*groups)
        print(f"\n  Kruskal-Wallis H-statistic: {h_stat:.4f}")
        print(f"  p-value: {p_value:.6f}")
        
        if p_value < 0.05:
            print("  → SIGNIFICANT (p < 0.05): Host geography DOES affect team travel.")
        else:
            print("  → NOT significant (p > 0.05): No evidence host geography affects travel.")


# ============================================================
# Q4: Does venue count drive distance? (Bivariate)
# ============================================================
def q4_venue_vs_distance(legs):
    """
    Test: Do teams visiting more venues travel more distance?
    Tools: Spearman rank correlation + Pearson correlation
    
    WHY BOTH?
    - Pearson measures LINEAR correlation (y = mx + b)
    - Spearman measures MONOTONIC correlation (any increasing pattern)
    Spearman is better when data is skewed (which ours is).
    """
    print("\n" + "=" * 60)
    print("Q4: Distinct Venues vs Total Distance (Correlation)")
    print("=" * 60)
    
    # Count distinct venues visited AND total distance per team
    team_stats = legs.groupby(
        ["tournament_year", "team_code"]
    ).agg(
        distinct_venues=("dest_venue_id", "nunique"),
        total_distance=("distance_km", "sum"),
    ).reset_index()
    
    # Pearson correlation
    pearson_r, pearson_p = stats.pearsonr(
        team_stats["distinct_venues"], team_stats["total_distance"]
    )
    
    # Spearman rank correlation
    spearman_rho, spearman_p = stats.spearmanr(
        team_stats["distinct_venues"], team_stats["total_distance"]
    )
    
    print(f"\n  Pearson r  = {pearson_r:.4f}  (p = {pearson_p:.6f})")
    print(f"  Spearman ρ = {spearman_rho:.4f}  (p = {spearman_p:.6f})")
    
    if spearman_p < 0.05:
        print("  → SIGNIFICANT: More venues visited → more distance traveled.")
    else:
        print("  → No significant relationship found.")


# ============================================================
# Q5: Which teams are travel outliers? (Outliers & Fairness)
# ============================================================
def q5_outlier_detection(legs):
    """
    Find travel burden outliers using Tukey's IQR Fence.
    
    HOW IT WORKS:
    Q1 = 25th percentile, Q3 = 75th percentile
    IQR = Q3 - Q1
    Upper Fence = Q3 + 1.5 × IQR
    Any team above the Upper Fence = OUTLIER
    """
    print("\n" + "=" * 60)
    print("Q5: Travel Burden Outliers (Tukey IQR Fence)")
    print("=" * 60)
    
    team_totals = legs.groupby(
        ["tournament_year", "team_code"]
    )["distance_km"].sum().reset_index()
    
    for year in sorted(team_totals["tournament_year"].unique()):
        year_data = team_totals[team_totals["tournament_year"] == year]
        distances = year_data["distance_km"]
        
        q1 = distances.quantile(0.25)
        q3 = distances.quantile(0.75)
        iqr = q3 - q1
        upper_fence = q3 + 1.5 * iqr
        
        outliers = year_data[year_data["distance_km"] > upper_fence]
        
        print(f"\n  {year}: Q1={q1:,.0f} Q3={q3:,.0f} IQR={iqr:,.0f} Fence={upper_fence:,.0f}")
        if len(outliers) > 0:
            print(f"    ⚠ OUTLIERS ({len(outliers)} teams):")
            for _, row in outliers.iterrows():
                print(f"      {row['team_code']}: {row['distance_km']:,.0f} km")
        else:
            print(f"    ✓ No outliers detected")


# ============================================================
# Q6: How much CO2e do scenarios save? (Scenario)
# ============================================================
def q6_scenario_comparison(legs):
    """
    Compare Official vs Clustered vs Rail Shift scenarios.
    (Only shows data for scenarios that exist in the dataset)
    """
    print("\n" + "=" * 60)
    print("Q6: 2026 Scenario CO2e Comparison")
    print("=" * 60)
    
    # Group by tournament year and scenario
    summary = legs.groupby(
        ["tournament_year", "scenario_name"]
    ).agg(
        total_distance_km=("distance_km", "sum"),
        total_co2e_kg=("team_co2e_kg", "sum"),
        leg_count=("leg_id", "count"),
    ).reset_index()
    
    summary["total_co2e_t"] = summary["total_co2e_kg"] / 1000
    
    print(f"\n  {'Year':<6} {'Scenario':<25} {'Legs':<6} {'Distance (km)':<15} {'CO2e (tonnes)':<15}")
    print("  " + "-" * 67)
    for _, row in summary.iterrows():
        print(f"  {row['tournament_year']:<6} {row['scenario_name']:<25} {row['leg_count']:<6} {row['total_distance_km']:<15,.0f} {row['total_co2e_t']:<15,.1f}")


# ============================================================
# MAIN
# ============================================================
def run_statistical_checks():
    """Run all 6 EDA statistical checks."""
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Longitudinal EDA & Statistical Validation (2010-2026)  ║")
    print("║  Owner: Sumit Prasad | Step 5 of 8                      ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    legs = load_data()
    if legs is None:
        return
    
    q1_distance_distribution(legs)
    q2_top_routes(legs)
    q3_cross_era_test(legs)
    q4_venue_vs_distance(legs)
    q5_outlier_detection(legs)
    q6_scenario_comparison(legs)
    
    print("\n" + "=" * 60)
    print("  ALL 6 EDA STATISTICAL CHECKS COMPLETE ✓")
    print("=" * 60)


if __name__ == "__main__":
    run_statistical_checks()
