"""
FIFA 2026 World Cup – Venue Allocation Optimizer
=================================================
Ponytail (full mode): smallest complete change.
Council verdict: Full CP-SAT, pre-computed integer distance matrix, no greedy pre-clustering.
Objective: minimize total team travel distance (sum of sequential match-to-match distances).
Baseline: greedy regional assignment (4 groups per cluster) used as comparison.

Usage:
    python3 venue_optimizer.py

Output:
    results/optimized_schedule.csv
    results/comparison_report.csv
    results/comparison_report.txt
"""

import os, time, itertools
import pandas as pd
import numpy as np
from ortools.sat.python import cp_model

# ---------------------------------------------------------------------------
# 1. PATHS
# ---------------------------------------------------------------------------
DATA_ROOT = "/tmp/fifa_data/FIFA_Raw_Package"
SCHED_CSV = f"{DATA_ROOT}/01_Tournament_Matches/2026/pre_tournament_fixtures/fifa_2026_pre_tournament_schedule.csv"
STAD_CSV  = f"{DATA_ROOT}/02_Stadiums/wc2026_stadium_metadata_verified.csv"
DIST_CSV  = f"{DATA_ROOT}/04_Transport_Networks/intercity_host_network_matrix.csv"

OUT_DIR   = os.path.join(
    "/Users/sumitpdgaya1984gmail.com/Documents/WEB Project/Prisha_Aryan_Sumit_Atharv_Project",
    "results"
)
os.makedirs(OUT_DIR, exist_ok=True)

# CO2e factors kg per km per person (team charter, 55 pax)
# shortcut: single haul factor per segment; real factor depends on aircraft/load
CO2_SHORT  = 15.99   # < 1500 km
CO2_MEDIUM = 19.59   # 1500–3500 km
CO2_LONG   = 37.01   # > 3500 km
TEAM_SIZE  = 55

# Solver time limit (seconds)
SOLVER_TIME_LIMIT = 180  # 3 min — fast enough for academic use; increase for better solution

# ---------------------------------------------------------------------------
# 2. LOAD DATA
# ---------------------------------------------------------------------------
print("Loading data...")
df_sched = pd.read_csv(SCHED_CSV)
df_sched["match_date"] = pd.to_datetime(df_sched["match_date"])
df_sched = df_sched.sort_values("match_date").reset_index(drop=True)

df_stad = pd.read_csv(STAD_CSV)
df_dist = pd.read_csv(DIST_CSV)

# ---------------------------------------------------------------------------
# 3. CITY INDEX & DISTANCE MATRIX
# ---------------------------------------------------------------------------
cities = df_stad["host_city"].tolist()          # 16 cities, indices 0-15
city_idx = {c: i for i, c in enumerate(cities)}

# Build integer km matrix (round to nearest km — linearises objective for CP-SAT)
N = len(cities)
dist_km = np.zeros((N, N), dtype=int)
for _, row in df_dist.iterrows():
    o, d = row["origin_city"], row["destination_city"]
    if o in city_idx and d in city_idx:
        dist_km[city_idx[o]][city_idx[d]] = int(round(row["great_circle_km"]))

city_capacity = {row["host_city"]: int(row["stadium_capacity_fifa"])
                 for _, row in df_stad.iterrows()}
city_cluster  = {row["host_city"]: row["regional_cluster_zone"]
                 for _, row in df_stad.iterrows()}

cluster_cities = {}
for city, cluster in city_cluster.items():
    cluster_cities.setdefault(cluster, []).append(city)

# ---------------------------------------------------------------------------
# 4. SCHEDULE ANALYSIS
# ---------------------------------------------------------------------------
M = len(df_sched)   # 104 matches

# Which city indices are eligible per match?
# Finals/semis: capacity >= 70000
# Quarter-finals: >= 68000
# Round of 16/32: >= 60000
# Group stage: any
def eligible_venues(round_name, capacity_floor=0):
    return [i for i, c in enumerate(cities) if city_capacity[c] >= capacity_floor]

capacity_floors = {
    "Final":                 70000,
    "Semi-final":            68000,
    "Quarter-final":         65000,
    "Round of 16":           60000,
    "Round of 32":           55000,
}

match_eligible = []
for _, row in df_sched.iterrows():
    r = str(row["round"])
    floor = capacity_floors.get(r, 0)
    match_eligible.append(eligible_venues(r, floor))

# Match datetime for conflict detection (same date = potential venue clash)
match_dates = df_sched["match_date"].tolist()

# Team sequences: team -> sorted list of match indices they play in
all_teams = set()
for _, row in df_sched.iterrows():
    if pd.notna(row["team1"]): all_teams.add(row["team1"])
    if pd.notna(row["team2"]): all_teams.add(row["team2"])

team_matches = {}  # team -> [match_index_sorted_by_date]
for team in all_teams:
    idxs = df_sched.index[
        (df_sched["team1"] == team) | (df_sched["team2"] == team)
    ].tolist()
    team_matches[team] = sorted(idxs, key=lambda i: match_dates[i])

# Groups
groups = df_sched["group"].dropna().unique().tolist()
group_matches = {}
for g in groups:
    group_matches[g] = df_sched.index[df_sched["group"] == g].tolist()

# ---------------------------------------------------------------------------
# 5. BASELINE (Greedy Regional Cluster Assignment)
# ---------------------------------------------------------------------------
# Assign 12 groups evenly: 4→East, 4→Central, 4→West
# Within each cluster pick the highest-capacity venue
# Knockout rounds: use the 4 largest stadiums (Mexico City, NY/NJ, Dallas, LA)

BASELINE_GROUP_CLUSTER = {
    "Group A": "Central", "Group B": "East",   "Group C": "East",   "Group D": "West",
    "Group E": "Central", "Group F": "East",   "Group G": "West",   "Group H": "Central",
    "Group I": "East",    "Group J": "West",   "Group K": "Central","Group L": "East",
}
# Council decision: enforce minimum groups per cluster to ensure all 16 host cities participate.
# 12 groups / 3 clusters = 4 each. Each cluster must host ≥ 3 groups (≥ 18 group matches).
# Knockout matches can go to any eligible cluster.
MIN_GROUPS_PER_CLUSTER = 3   # enforce 3-4-5 distribution at minimum

# Pick the representative city per group (highest capacity in that cluster)
def pick_city_for_cluster(cluster):
    candidates = cluster_cities[cluster]
    return max(candidates, key=lambda c: city_capacity[c])

# Baseline venue assignment: group matches → cluster representative city
# Knockout: assign in capacity order (biggest venues first, round-robin per date)
baseline_city = {}
for g, idxs in group_matches.items():
    cluster = BASELINE_GROUP_CLUSTER[g]
    city = pick_city_for_cluster(cluster)
    for i in idxs:
        baseline_city[i] = city

# Knockout order by capacity
knockout_pool = sorted(
    [c for c in cities if city_capacity[c] >= 55000],
    key=lambda c: -city_capacity[c]
)
knockout_idxs = df_sched.index[df_sched["group"].isna()].tolist()
kn_sorted = sorted(knockout_idxs, key=lambda i: match_dates[i])
for rank, i in enumerate(kn_sorted):
    baseline_city[i] = knockout_pool[rank % len(knockout_pool)]

def compute_travel(venue_map):
    """
    venue_map: dict match_idx -> city name
    Returns (total_km, total_co2e_kg, per_team dict)
    """
    total_km = 0
    total_co2 = 0
    per_team = {}
    for team, idxs in team_matches.items():
        km = 0
        co2 = 0
        for a, b in zip(idxs, idxs[1:]):
            ca = venue_map.get(a)
            cb = venue_map.get(b)
            if ca is None or cb is None:
                continue
            d = dist_km[city_idx[ca]][city_idx[cb]]
            km += d
            # CO2e per person * team size; factor depends on haul
            if d < 1500:
                factor = CO2_SHORT
            elif d < 3500:
                factor = CO2_MEDIUM
            else:
                factor = CO2_LONG
            co2 += d * factor * TEAM_SIZE
        per_team[team] = {"km": km, "co2e_kg": co2}
        total_km += km
        total_co2 += co2
    return total_km, total_co2, per_team

baseline_total_km, baseline_co2, baseline_per_team = compute_travel(baseline_city)
print(f"Baseline total team travel: {baseline_total_km:,} km | CO2e: {baseline_co2/1e6:.1f} t")

# ---------------------------------------------------------------------------
# 6. CP-SAT MODEL
# ---------------------------------------------------------------------------
print("\nBuilding CP-SAT model...")
model = cp_model.CpModel()

# Decision variables: venue[i] in eligible_venues for match i
venue_var = {}
for i in range(M):
    eligible = match_eligible[i]
    if len(eligible) == 1:
        venue_var[i] = model.NewConstant(eligible[0])
    else:
        venue_var[i] = model.NewIntVarFromDomain(
            cp_model.Domain.FromValues(eligible), f"v_{i}"
        )

# CONSTRAINT 1: No two matches on the same date at the same venue
dates_to_matches = {}
for i, d in enumerate(match_dates):
    dates_to_matches.setdefault(d, []).append(i)

for d, idxs in dates_to_matches.items():
    if len(idxs) > 1:
        for a, b in itertools.combinations(idxs, 2):
            # a and b cannot share venue
            model.Add(venue_var[a] != venue_var[b])

# CONSTRAINT 2: Group stage geographic consistency
# Each group's matches must all be in the same regional cluster.
# Cluster membership: pre-compute city->cluster index
cluster_names = list(cluster_cities.keys())   # ['East', 'Central', 'West']
cluster_of = [cluster_names.index(city_cluster[c]) for c in cities]  # city_idx → cluster_idx

# Same-cluster pairs lookup (256 max — small)
same_cluster_pairs = [(ca, cb) for ca in range(N) for cb in range(N)
                      if cluster_of[ca] == cluster_of[cb]]

for g, idxs in group_matches.items():
    for a, b in zip(idxs, idxs[1:]):
        model.AddAllowedAssignments([venue_var[a], venue_var[b]], same_cluster_pairs)

# CONSTRAINT 2b: Minimum groups per cluster (ensures all 3 clusters host ≥ 3 groups).
# For each group, introduce cluster-assignment int var (0=East, 1=Central, 2=West)
# derived from the rep match venue.
# Encode: group_cluster[g] = cluster_of[venue_var[rep_match]]
# Use AddElement: group_cluster_var = cluster_of[venue_var[rep_match]]

group_cluster_var = {}  # group -> IntVar in {0,1,2}
for g, idxs in group_matches.items():
    rep = idxs[0]
    # cluster_of is a list of 16 ints (0=East,1=Central,2=West indexed by city)
    gc_var = model.NewIntVar(0, len(cluster_names)-1, f"gc_{g}")
    model.AddElement(venue_var[rep], cluster_of, gc_var)
    group_cluster_var[g] = gc_var

# Min MIN_GROUPS_PER_CLUSTER groups per cluster
for cl_idx in range(len(cluster_names)):
    # count of groups assigned to this cluster >= MIN_GROUPS_PER_CLUSTER
    indicator_bools = []
    for g in group_matches:
        b = model.NewBoolVar(f"grp_{g}_cl{cl_idx}")
        model.Add(group_cluster_var[g] == cl_idx).OnlyEnforceIf(b)
        model.Add(group_cluster_var[g] != cl_idx).OnlyEnforceIf(b.Not())
        indicator_bools.append(b)
    model.Add(sum(indicator_bools) >= MIN_GROUPS_PER_CLUSTER)

# CONSTRAINT 3: Rest/travel feasibility
# If same team plays match i then match j (consecutive), and date gap < 4 days,
# the two venues must be in the same cluster (travel > 1500km within 72h is infeasible).
# shortcut: 4-day gap threshold; full hour/distance calc would need match times
for team, idxs in team_matches.items():
    for a, b in zip(idxs, idxs[1:]):
        date_a = match_dates[a]
        date_b = match_dates[b]
        gap_days = (date_b - date_a).days
        if gap_days < 4:
            # Must be in the same cluster
            model.AddAllowedAssignments([venue_var[a], venue_var[b]], same_cluster_pairs)

# OBJECTIVE: Minimize total team travel distance
# For each team and each consecutive match pair (a, b):
# travel_cost = dist_km[venue_var[a]][venue_var[b]]
# Since venue_var are integer vars over city indices, and dist_km is a 2D array,
# we linearise by introducing auxiliary variables.
#
# For each (team, pair (a,b)): introduce segment_dist[team][a,b]
# Encode: segment_dist = dist_km[va][vb] where va=venue_var[a], vb=venue_var[b]
# Use AddElement or build table lookup.
#
# CP-SAT doesn't have a 2D element directly. We linearise:
# For each pair (ca, cb): if venue_var[a]==ca AND venue_var[b]==cb → dist = dist_km[ca][cb]
# Use: element over a 1D flattened index = va * N + vb

travel_terms = []

for team, idxs in team_matches.items():
    for a, b in zip(idxs, idxs[1:]):
        date_a = match_dates[a]
        date_b = match_dates[b]
        # Flatten: index = va * N + vb  → dist = dist_km.flatten()[index]
        flat_dist = dist_km.flatten().tolist()  # 256 values
        
        # Create linear index variable: va * N + vb
        idx_var = model.NewIntVar(0, N * N - 1, f"idx_{team}_{a}_{b}")
        # idx_var = venue_var[a] * N + venue_var[b]
        model.Add(idx_var == venue_var[a] * N + venue_var[b])
        
        # seg_dist[team, a, b] = flat_dist[idx_var]
        max_dist = int(dist_km.max())
        seg_var = model.NewIntVar(0, max_dist, f"seg_{team}_{a}_{b}")
        model.AddElement(idx_var, flat_dist, seg_var)
        travel_terms.append(seg_var)

model.Minimize(sum(travel_terms))

# ---------------------------------------------------------------------------
# 7. SOLVE
# ---------------------------------------------------------------------------
print(f"Solving with CP-SAT (time limit: {SOLVER_TIME_LIMIT}s)...")
solver = cp_model.CpSolver()
solver.parameters.max_time_in_seconds = SOLVER_TIME_LIMIT
solver.parameters.num_search_workers = 8   # parallel workers
solver.parameters.log_search_progress = True

t0 = time.time()
status = solver.Solve(model)
elapsed = time.time() - t0

STATUS_NAMES = {
    cp_model.OPTIMAL:    "OPTIMAL",
    cp_model.FEASIBLE:   "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.UNKNOWN:    "UNKNOWN",
}
print(f"\nStatus: {STATUS_NAMES.get(status, status)} | Time: {elapsed:.1f}s")

if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
    print("No feasible solution found. Check constraints.")
    exit(1)

# ---------------------------------------------------------------------------
# 8. EXTRACT SOLUTION
# ---------------------------------------------------------------------------
opt_city = {}
for i in range(M):
    vi = solver.Value(venue_var[i])
    opt_city[i] = cities[vi]

opt_total_km, opt_co2, opt_per_team = compute_travel(opt_city)
print(f"Optimized total team travel: {opt_total_km:,} km | CO2e: {opt_co2/1e6:.1f} t")
pct_km   = 100 * (baseline_total_km - opt_total_km) / baseline_total_km
pct_co2  = 100 * (baseline_co2 - opt_co2) / baseline_co2
print(f"Reduction: {pct_km:.1f}% travel km | {pct_co2:.1f}% CO2e")

# ---------------------------------------------------------------------------
# 9. OUTPUT FILES
# ---------------------------------------------------------------------------
# 9a. Optimized schedule CSV
rows = []
for i, row in df_sched.iterrows():
    rows.append({
        "match_index":    i,
        "match_date":     row["match_date"].date(),
        "round":          row["round"],
        "group":          row["group"],
        "team1":          row["team1"],
        "team2":          row["team2"],
        "optimized_city": opt_city[i],
        "baseline_city":  baseline_city[i],
        "cluster":        city_cluster[opt_city[i]],
        "capacity":       city_capacity[opt_city[i]],
    })
df_out = pd.DataFrame(rows)
df_out.to_csv(f"{OUT_DIR}/optimized_schedule.csv", index=False)
print(f"\nSchedule saved → {OUT_DIR}/optimized_schedule.csv")

# 9b. Per-team comparison
team_rows = []
for team in sorted(all_teams):
    b = baseline_per_team.get(team, {"km": 0, "co2e_kg": 0})
    o = opt_per_team.get(team, {"km": 0, "co2e_kg": 0})
    pct = 100 * (b["km"] - o["km"]) / b["km"] if b["km"] > 0 else 0
    team_rows.append({
        "team": team,
        "baseline_km":    b["km"],
        "optimized_km":   o["km"],
        "reduction_km":   b["km"] - o["km"],
        "pct_reduction":  round(pct, 1),
        "baseline_co2e_kg":  round(b["co2e_kg"]),
        "optimized_co2e_kg": round(o["co2e_kg"]),
    })
df_cmp = pd.DataFrame(team_rows)
df_cmp.to_csv(f"{OUT_DIR}/comparison_report.csv", index=False)

# 9c. Text summary
summary = f"""
=== FIFA 2026 VENUE OPTIMIZATION REPORT ===
Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}
Solver status: {STATUS_NAMES.get(status, status)}
Solve time: {elapsed:.1f}s
Solver objective: {int(solver.ObjectiveValue()):,} km

BASELINE (Greedy Regional Cluster Assignment):
  Total team travel:  {baseline_total_km:>12,} km
  CO2e emissions:     {baseline_co2/1e6:>12.1f} tonnes

OPTIMIZED (CP-SAT Full Model):
  Total team travel:  {opt_total_km:>12,} km
  CO2e emissions:     {opt_co2/1e6:>12.1f} tonnes

REDUCTION:
  Travel distance:    {baseline_total_km - opt_total_km:>12,} km  ({pct_km:.1f}%)
  CO2e emissions:     {(baseline_co2 - opt_co2)/1e6:>12.1f} tonnes  ({pct_co2:.1f}%)

TOP 10 TEAM IMPROVEMENTS:
{df_cmp.sort_values('reduction_km', ascending=False).head(10)[['team','baseline_km','optimized_km','pct_reduction']].to_string(index=False)}

VENUE ASSIGNMENT SUMMARY (Optimized):
{df_out.groupby('optimized_city').size().sort_values(ascending=False).to_string()}
"""
with open(f"{OUT_DIR}/comparison_report.txt", "w") as f:
    f.write(summary)
print(summary)
print(f"Reports saved → {OUT_DIR}/")
