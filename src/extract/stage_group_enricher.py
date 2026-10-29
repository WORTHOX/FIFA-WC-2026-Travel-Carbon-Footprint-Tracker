"""
============================================================
stage_group_enricher.py — Enriches Kaggle Historical Data
============================================================
PURPOSE:
    Kaggle's results.csv does NOT have 'stage' or 'group_name'
    columns. This script adds them automatically using:
      1. Chronological ordering (match 1-48 = Group Stage, etc.)
      2. Graph-based group reconstruction (connected components)

OWNER: Prisha Kumar (M1: Days 1-3)

INPUT:  data/raw/results.csv  (Kaggle download)
OUTPUT: data/bronze/historical_wc_matches_enriched.parquet

HOW IT WORKS:
    For each World Cup year (2010, 2014, 2018, 2022):
    - Sort all 64 matches by date
    - Matches 1-48  → "Group Stage"
    - Matches 49-56 → "Round of 16"
    - Matches 57-60 → "Quarter-finals"
    - Matches 61-62 → "Semi-finals"
    - Match 63      → "Third-place"
    - Match 64      → "Final"
    
    For group names (A through H):
    - Build a graph where teams are nodes
    - Connect two teams if they played each other in Group Stage
    - Each connected component = one group (4 teams that all played each other)
============================================================
"""

import pandas as pd
import networkx as nx
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
BRONZE_DIR = os.path.join(PROJECT_ROOT, "data", "bronze")


def assign_stage(match_number):
    """
    Given a match number (1 to 64), return the tournament stage.
    
    This works because FIFA schedules World Cup matches in a fixed order:
    - First 48 matches are always Group Stage (6 matches per group × 8 groups)
    - Then 8 Round of 16 matches
    - Then 4 Quarter-finals
    - Then 2 Semi-finals
    - Then Third-place playoff
    - Then the Final
    
    Parameters:
        match_number (int): Match number from 1 to 64
    
    Returns:
        str: Stage name like "Group Stage" or "Final"
    """
    if match_number <= 48:
        return "Group Stage"
    elif match_number <= 56:
        return "Round of 16"
    elif match_number <= 60:
        return "Quarter-finals"
    elif match_number <= 62:
        return "Semi-finals"
    elif match_number == 63:
        return "Third-place"
    else:
        return "Final"


def reconstruct_groups(group_stage_matches):
    """
    Automatically figure out which teams are in which group
    using a graph-based approach (connected components).
    
    IDEA: In the group stage, a team ONLY plays teams from its
    own group. So if we draw lines between teams that played 
    each other, teams in the same group will form a connected
    cluster (component) in the graph.
    
    Parameters:
        group_stage_matches (DataFrame): Only the first 48 matches
    
    Returns:
        dict: Maps team name → group name (e.g., "Brazil" → "Group A")
    """
    # Create an empty graph
    graph = nx.Graph()
    
    # Add an edge (connection) between home_team and away_team for each match
    for _, match in group_stage_matches.iterrows():
        graph.add_edge(match["home_team"], match["away_team"])
    
    # Find connected components (clusters of teams that played each other)
    # Sort components alphabetically so Group A always starts with the
    # team whose name comes first in alphabetical order
    components = sorted(
        nx.connected_components(graph),
        key=lambda teams: sorted(list(teams))[0]
    )
    
    # Assign group labels: Group A, Group B, ... Group H
    team_to_group = {}
    for group_index, teams_in_group in enumerate(components):
        group_label = f"Group {chr(65 + group_index)}"  # chr(65) = 'A', chr(66) = 'B', etc.
        for team in teams_in_group:
            team_to_group[team] = group_label
    
    return team_to_group


def enrich_one_tournament(tournament_df, year):
    """
    Enrich a single World Cup year with stage and group columns.
    
    Parameters:
        tournament_df (DataFrame): All 64 matches for one World Cup year
        year (int): Tournament year (2010, 2014, 2018, or 2022)
    
    Returns:
        DataFrame: Same data with 'stage', 'group_name', 'match_num' added
    """
    print(f"\n  Processing {year} World Cup ({len(tournament_df)} matches)...")
    
    # Sort by date to get correct chronological order
    df = tournament_df.sort_values("match_date").reset_index(drop=True)
    
    # Add match number (1 to 64)
    df["match_num"] = df.index + 1
    
    # Add tournament year
    df["tournament_year"] = year
    
    # --- Step 1: Assign stage based on match number ---
    df["stage"] = df["match_num"].apply(assign_stage)
    print(f"    ✓ Stages assigned: {df['stage'].value_counts().to_dict()}")
    
    # --- Step 2: Reconstruct group names ---
    group_matches = df[df["stage"] == "Group Stage"]
    team_to_group = reconstruct_groups(group_matches)
    
    # For group stage matches, assign the actual group name
    # For knockout matches, use the stage name as the group_name
    df["group_name"] = df.apply(
        lambda row: team_to_group.get(row["home_team"], "Unknown") 
                    if row["stage"] == "Group Stage" 
                    else row["stage"],
        axis=1
    )
    
    # Print group assignments for verification
    groups_found = len(set(team_to_group.values()))
    print(f"    ✓ Groups reconstructed: {groups_found} groups found")
    for group_name in sorted(set(team_to_group.values())):
        teams = [t for t, g in team_to_group.items() if g == group_name]
        print(f"      {group_name}: {', '.join(sorted(teams))}")
    
    return df


def run_enricher():
    """
    Main function: Load Kaggle data, enrich all 4 historical World Cups.
    """
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Stage & Group Enricher for Kaggle 2010-2022 Data       ║")
    print("║  Owner: Prisha Kumar | Step 2a of 8                     ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    # ----------------------------------------------------------
    # Load Kaggle results.csv
    # ----------------------------------------------------------
    kaggle_file = os.path.join(RAW_DIR, "results.csv")
    
    if not os.path.exists(kaggle_file):
        print(f"\n  ⚠ File not found: {kaggle_file}")
        print("  Please download the Kaggle 'International Football Results' dataset")
        print("  and place 'results.csv' in the data/raw/ folder.")
        print("  Download: https://www.kaggle.com/datasets/martj42/international-football-results-from-1872-to-2017")
        return None
    
    print(f"\n  Loading: {kaggle_file}")
    all_results = pd.read_csv(kaggle_file)
    all_results["match_date"] = pd.to_datetime(all_results["date"])
    print(f"  Total rows in Kaggle file: {len(all_results):,}")
    
    # ----------------------------------------------------------
    # Filter only FIFA World Cup matches for our 4 years
    # ----------------------------------------------------------
    wc_years = [2010, 2014, 2018, 2022]
    
    # Filter for FIFA World Cup tournament
    wc_matches = all_results[all_results["tournament"] == "FIFA World Cup"].copy()
    wc_matches["year"] = wc_matches["match_date"].dt.year
    
    # Keep only our 4 target years
    wc_matches = wc_matches[wc_matches["year"].isin(wc_years)].copy()
    print(f"\n  FIFA World Cup matches found: {len(wc_matches)}")
    
    # ----------------------------------------------------------
    # Enrich each tournament year
    # ----------------------------------------------------------
    enriched_list = []
    
    for year in wc_years:
        year_matches = wc_matches[wc_matches["year"] == year].copy()
        
        # Each World Cup should have exactly 64 matches
        if len(year_matches) != 64:
            print(f"  ⚠ WARNING: {year} has {len(year_matches)} matches (expected 64)")
        
        enriched = enrich_one_tournament(year_matches, year)
        enriched_list.append(enriched)
    
    # ----------------------------------------------------------
    # Combine all 4 tournaments into one DataFrame
    # ----------------------------------------------------------
    all_enriched = pd.concat(enriched_list, ignore_index=True)
    
    # Select and rename columns to match our standard schema
    output_columns = [
        "tournament_year", "match_num", "match_date", "stage", "group_name",
        "home_team", "away_team", "home_score", "away_score",
        "city", "country", "neutral"
    ]
    all_enriched = all_enriched[output_columns]
    
    # ----------------------------------------------------------
    # Save as Parquet in Bronze layer
    # ----------------------------------------------------------
    os.makedirs(BRONZE_DIR, exist_ok=True)
    output_file = os.path.join(BRONZE_DIR, "historical_wc_matches_enriched.parquet")
    all_enriched.to_parquet(output_file, index=False)
    
    print("\n" + "=" * 60)
    print(f"  ✓ Enriched historical matches saved to:")
    print(f"    {output_file}")
    print(f"  ✓ Total matches: {len(all_enriched)} (should be 256 = 64 × 4)")
    print(f"  ✓ Columns: {list(all_enriched.columns)}")
    print("=" * 60)
    
    return all_enriched


# ----------------------------------------------------------
# RUN
# ----------------------------------------------------------
if __name__ == "__main__":
    result = run_enricher()
