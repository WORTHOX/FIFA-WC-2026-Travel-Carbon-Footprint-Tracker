"""2026 match-to-venue assignment and schedule audit services."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import pandas as pd

from .event_impact import event_impact
from .travel import TravelCosts, constrain_bookings, recovery_windows


PROJECT_ROOT = Path(__file__).resolve().parents[2]
INTERACTIVE_SEARCH_SECONDS = (10, 20, 40)
_KICKOFF_PATTERN = re.compile(r"(?P<time>\d{1,2}:\d{2})\s+UTC(?P<offset>[+-]\d{1,2})")
_VENUE_COLUMNS = ("stadium_id", "host_city", "stadium_name_fifa_en", "stadium_name_fifa_2026", "stadium_name_commercial")


_OPENFOOTBALL_CITY_ALIAS = {
    "Boston (Foxborough)": "Boston",
    "Dallas (Arlington)": "Dallas",
    "Guadalajara (Zapopan)": "Guadalajara",
    "Los Angeles (Inglewood)": "Los Angeles",
    "Miami (Miami Gardens)": "Miami",
    "Monterrey (Guadalupe)": "Monterrey",
    "New York/New Jersey (East Rutherford)": "New York / New Jersey",
    "San Francisco Bay Area (Santa Clara)": "San Francisco Bay Area",
}

@dataclass(frozen=True)
class TournamentInputs:
    schedule: pd.DataFrame
    venues: pd.DataFrame
    distance_km: tuple[tuple[int, ...], ...]
    venue_index: dict[str, int]
    team_paths: dict[str, tuple[int, ...]]
    minimum_venues: int
    minimum_rest_hours: int
    capacity_floors: dict[str, int]
    opening_match_index: int
    data_warnings: tuple[str, ...]
    costs: TravelCosts
    booking_windows: list[tuple[int, ...]]
    grounds_path: Path


@dataclass(frozen=True)
class SolverRun:
    assignment: dict[int, str]
    distance_km: int
    status: str
    carbon_kg: int
    best_bound_kg: int | None
    solve_seconds: float

    @property
    def relative_gap(self) -> float | None:
        if self.best_bound_kg is None or self.carbon_kg == 0:
            return None
        return abs(self.carbon_kg - self.best_bound_kg) / self.carbon_kg

    def preferred_to(self, previous: SolverRun | None, *, maximize: bool = False) -> bool:
        if previous is None:
            return True
        if self.carbon_kg != previous.carbon_kg:
            return self.carbon_kg > previous.carbon_kg if maximize else self.carbon_kg < previous.carbon_kg
        if (self.status == "OPTIMAL") != (previous.status == "OPTIMAL"):
            return self.status == "OPTIMAL"
        if self.best_bound_kg is None:
            return False
        if previous.best_bound_kg is None:
            return True
        return self.best_bound_kg < previous.best_bound_kg if maximize else self.best_bound_kg > previous.best_bound_kg


@dataclass(frozen=True)
class OptimizationResult:
    high_travel_reference: SolverRun | None
    best_found: SolverRun
    reference_error: str | None = None
    search_savings_kg: int | None = None


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"{label} is missing required columns: {', '.join(missing)}")


def _parse_kickoff(match_date: str, match_time: str) -> datetime:
    match = _KICKOFF_PATTERN.search(str(match_time))
    if not match:
        raise ValueError(f"Cannot parse kickoff time {match_time!r} for {match_date}")
    local = datetime.strptime(f"{match_date} {match.group('time')}", "%Y-%m-%d %H:%M")
    offset = timezone(timedelta(hours=int(match.group("offset"))))
    return local.replace(tzinfo=offset).astimezone(timezone.utc)


def load_2026_inputs(project_root: Path = PROJECT_ROOT) -> TournamentInputs:
    """Load the versioned local 2026 fixture, venue, network, and rule inputs."""
    raw_package = project_root / "Collection/FIFA_Raw_Package"
    matches_path = (
        raw_package
        / "01_Tournament_Matches/2026/pre_tournament_fixtures/"
        / "fifa_2026_pre_tournament_schedule.csv"
    )
    venues_path = raw_package / "02_Stadiums/wc2026_stadium_metadata_verified.csv"
    distances_path = raw_package / "04_Transport_Networks/intercity_host_network_matrix.csv"
    format_path = raw_package / "10_Tournament_Constraints/tournament_format_2026_specifications.json"
    capacity_rules_path = project_root / "data/reference/fifa_2026_capacity_thresholds.csv"

    required_paths = (matches_path, venues_path, distances_path, format_path, capacity_rules_path)
    missing_paths = [str(path) for path in required_paths if not path.is_file()]
    if missing_paths:
        raise FileNotFoundError("Required 2026 planning inputs not found: " + "; ".join(missing_paths))

    schedule = pd.read_csv(matches_path)
    venues = pd.read_csv(venues_path)
    distances = pd.read_csv(distances_path)
    capacity_rules = pd.read_csv(capacity_rules_path)
    tournament_format = json.loads(format_path.read_text(encoding="utf-8"))

    _require_columns(schedule, {"match_date", "match_time", "round", "group", "team1", "team2"}, "2026 schedule")
    _require_columns(venues, {"stadium_id", "host_city", "stadium_capacity_fifa", "regional_cluster_zone", "latitude", "longitude"}, "2026 venues")
    _require_columns(distances, {"origin_city", "destination_city", "great_circle_km"}, "city distance matrix")
    _require_columns(capacity_rules, {"stage_key", "minimum_capacity"}, "capacity rule registry")

    expected_matches = int(tournament_format["total_tournament_matches"])
    expected_venues = int(tournament_format["stadium_count"])
    if len(schedule) != expected_matches:
        raise ValueError(f"Expected {expected_matches} matches, found {len(schedule)}")
    if schedule[["match_date", "match_time", "round", "team1", "team2"]].isna().any().any():
        raise ValueError("Schedule dates, kickoff times, round labels, and participants must be complete")
    if len(venues) != expected_venues or venues["stadium_id"].duplicated().any():
        raise ValueError(f"Expected {expected_venues} venues with unique IDs")
    if venues[["stadium_id", "host_city", "regional_cluster_zone", "stadium_capacity_fifa", "latitude", "longitude"]].isna().any().any():
        raise ValueError("Venue IDs, cities, clusters, capacities, and coordinates must be complete")
    if venues["host_city"].duplicated().any():
        raise ValueError("This fixed-host optimizer expects one venue per host city")

    schedule = schedule.reset_index(drop=True).copy()
    for column in ("round", "team1", "team2"):
        schedule[column] = schedule[column].astype(str).str.strip()
    schedule["group"] = schedule["group"].map(
        lambda value: value.strip() if isinstance(value, str) else value
    )
    if schedule.duplicated(["match_date", "match_time", "round", "group", "team1", "team2"]).any():
        raise ValueError("The schedule contains duplicate fixture rows")
    schedule["kickoff_utc"] = [
        _parse_kickoff(row.match_date, row.match_time) for row in schedule.itertuples()
    ]
    ordered_indices = sorted(
        schedule.index,
        key=lambda index: (
            schedule.at[index, "kickoff_utc"],
            str(schedule.at[index, "team1"]),
            str(schedule.at[index, "team2"]),
        ),
    )
    match_ids = {index: f"M{rank:03d}" for rank, index in enumerate(ordered_indices, start=1)}
    schedule["match_id"] = [match_ids[index] for index in schedule.index]
    schedule["match_date"] = pd.to_datetime(schedule["match_date"]).dt.date
    venues = venues.reset_index(drop=True).copy()
    venues["stadium_id"] = venues["stadium_id"].astype(str).str.strip()
    venues["host_city"] = venues["host_city"].astype(str).str.strip()
    venues["regional_cluster_zone"] = venues["regional_cluster_zone"].astype(str).str.strip()
    venues["stadium_capacity_fifa"] = pd.to_numeric(venues["stadium_capacity_fifa"], errors="raise").astype(int)

    cities = venues["host_city"].tolist()
    city_index = {city: index for index, city in enumerate(cities)}
    venue_index = dict(zip(venues["stadium_id"].astype(str), range(len(venues))))
    distance_matrix = [[0] * len(cities) for _ in cities]
    seen_pairs: set[tuple[str, str]] = set()
    for row in distances.itertuples():
        origin, destination = str(row.origin_city).strip(), str(row.destination_city).strip()
        if origin not in city_index or destination not in city_index:
            continue
        pair = (origin, destination)
        if pair in seen_pairs:
            raise ValueError(f"Duplicate city-distance row: {origin} to {destination}")
        seen_pairs.add(pair)
        distance_matrix[city_index[origin]][city_index[destination]] = int(round(float(row.great_circle_km)))
    expected_pairs = len(cities) ** 2
    if len(seen_pairs) != expected_pairs:
        raise ValueError(f"Distance matrix has {len(seen_pairs)} of {expected_pairs} required city pairs")
    if any(distance_matrix[i][j] != distance_matrix[j][i] for i in range(len(cities)) for j in range(len(cities))):
        raise ValueError("City-distance matrix must be symmetric for this route-distance objective")

    kickoff_order = schedule.sort_values("kickoff_utc").index.tolist()
    opening_match_index = kickoff_order[0]
    teams: dict[str, list[int]] = {}
    for index, row in schedule.iterrows():
        for team in (str(row.team1).strip(), str(row.team2).strip()):
            teams.setdefault(team, []).append(index)
    if len(teams) != int(tournament_format["teams_count"]):
        raise ValueError(
            f"Expected {tournament_format['teams_count']} distinct teams, found {len(teams)}"
        )
    group_match_count = int(schedule["group"].notna().sum())
    if group_match_count != int(tournament_format["group_stage_matches"]):
        raise ValueError(
            f"Expected {tournament_format['group_stage_matches']} group fixtures, found {group_match_count}"
        )
    if schedule.loc[schedule["group"].notna(), "group"].nunique() != int(tournament_format["groups_count"]):
        raise ValueError(f"Expected {tournament_format['groups_count']} groups in the schedule")
    team_paths = {
        team: tuple(sorted(indices, key=lambda index: schedule.at[index, "kickoff_utc"]))
        for team, indices in teams.items()
    }

    minimum_rest_hours = int(tournament_format["minimum_rest_days_between_matches"]) * 24
    rest_violations = [
        f"{team}: consecutive listed fixtures are {(schedule.at[b, 'kickoff_utc'] - schedule.at[a, 'kickoff_utc']).total_seconds() / 3600:.1f} hours apart"
        for team, matches in team_paths.items()
        for a, b in zip(matches, matches[1:])
        if (schedule.at[b, "kickoff_utc"] - schedule.at[a, "kickoff_utc"]).total_seconds() < minimum_rest_hours * 3600
    ]
    if rest_violations:
        raise ValueError("The supplied fixture violates its minimum kickoff interval: " + "; ".join(rest_violations[:5]))

    capacity_floors = {
        str(row.stage_key).strip().casefold(): int(row.minimum_capacity)
        for row in capacity_rules.itertuples()
    }
    if not {"group", "final", "opening match", "semi-final"}.issubset(capacity_floors):
        raise ValueError("Capacity rule registry is missing one or more required stage rules")
    unknown_stages = sorted({
        _stage_key(row, index, opening_match_index)
        for index, row in schedule.iterrows()
        if _stage_key(row, index, opening_match_index) not in capacity_floors
    })
    if unknown_stages:
        raise ValueError("Capacity rule registry has no threshold for: " + ", ".join(unknown_stages))

    costs = TravelCosts(project_root, distance_matrix, list(zip(venues.latitude, venues.longitude)), team_paths, team_only=True)
    warnings = (
        "The reference grounds come from the packaged OpenFootball data for the listed fixtures.",
        "Knockout participants are treated as the listed fixture scenario; bracket-slot uncertainty is not modeled in this first slice.",
        "Carbon estimates use proxy team home airports and modeled road or air legs.",
        "The 72-hour rule checks kickoff-to-kickoff intervals only; travel time and post-match recovery are not available.",
    )
    return TournamentInputs(
        schedule=schedule,
        venues=venues,
        distance_km=tuple(tuple(row) for row in distance_matrix),
        venue_index=venue_index,
        team_paths=team_paths,
        minimum_venues=expected_venues,
        minimum_rest_hours=minimum_rest_hours,
        capacity_floors=capacity_floors,
        opening_match_index=opening_match_index,
        data_warnings=warnings,
        costs=costs,
        booking_windows=recovery_windows(schedule.kickoff_utc.tolist(), costs.hours),
        grounds_path=matches_path.with_name("openfootball_worldcup_2026.json"),
    )


def load_official_openfootball_assignment(inputs: TournamentInputs) -> dict[int, str]:
    """Map the 104 actual 2026 grounds in openfootball_worldcup_2026.json to stadium IDs."""
    payload = json.loads(inputs.grounds_path.read_text(encoding="utf-8"))
    city_to_id = dict(zip(inputs.venues["host_city"].astype(str), inputs.venues["stadium_id"].astype(str)))
    lookup = {
        (str(m["date"]), str(m["team1"]).strip(), str(m["team2"]).strip()): _OPENFOOTBALL_CITY_ALIAS.get(
            str(m["ground"]), str(m["ground"])
        )
        for m in payload["matches"]
    }
    assignment: dict[int, str] = {}
    for idx, row in inputs.schedule.iterrows():
        key = (str(row["match_date"]), str(row["team1"]).strip(), str(row["team2"]).strip())
        city = lookup.get(key)
        if not city or city not in city_to_id:
            raise ValueError(f"Could not match official 2026 fixture ground for {key}")
        assignment[idx] = city_to_id[city]
    return assignment


def _stage_key(row: pd.Series, match_index: int, opening_index: int) -> str:
    if match_index == opening_index:
        return "opening match"
    if pd.notna(row["group"]):
        return "group"
    return str(row["round"]).strip().casefold()


def _eligible_venues(inputs: TournamentInputs, match_index: int) -> list[int]:
    row = inputs.schedule.iloc[match_index]
    stage = _stage_key(row, match_index, inputs.opening_match_index)
    floor = inputs.capacity_floors.get(stage, inputs.capacity_floors["group"])
    return [
        index
        for index, venue in inputs.venues.iterrows()
        if int(venue["stadium_capacity_fifa"]) >= floor
    ]


def _build_model(inputs: TournamentInputs, maximize: bool) -> tuple[Any, dict[int, Any], Any]:
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    match_count, venue_count = len(inputs.schedule), len(inputs.venues)
    assign: dict[tuple[int, int], cp_model.IntVar] = {}
    venue_choice: dict[int, cp_model.IntVar] = {}
    eligible_by_match = {index: _eligible_venues(inputs, index) for index in range(match_count)}

    for match_index, eligible in eligible_by_match.items():
        if not eligible:
            row = inputs.schedule.iloc[match_index]
            stage = _stage_key(row, match_index, inputs.opening_match_index)
            raise ValueError(f"No venue meets the {stage} capacity threshold for {row.match_id}")
        for venue_index in eligible:
            assign[match_index, venue_index] = model.NewBoolVar(f"m{match_index}_v{venue_index}")
        model.AddExactlyOne(assign[match_index, venue_index] for venue_index in eligible)
        choice = model.NewIntVar(0, venue_count - 1, f"venue_for_match_{match_index}")
        model.Add(choice == sum(venue_index * assign[match_index, venue_index] for venue_index in eligible))
        venue_choice[match_index] = choice

    constrain_bookings(model, assign, inputs.booking_windows, venue_count)

    min_venue_matches, max_venue_matches, max_late_ko = 4, 9, 2
    late_ko_indices = {
        index
        for index, row in inputs.schedule.iterrows()
        if any(tag in str(row["round"]).casefold() for tag in ("quarter", "semi", "third", "final"))
    }
    for venue_index in range(venue_count):
        variables = [assign[i, venue_index] for i in range(match_count) if (i, venue_index) in assign]
        # All 16 fixed hosts must stage 4–9 matches, as checked by evaluate_assignment.
        model.AddLinearConstraint(sum(variables), min_venue_matches, max_venue_matches)
        late_vars = [assign[i, venue_index] for i in late_ko_indices if (i, venue_index) in assign]
        if len(late_vars) > max_late_ko:
            model.Add(sum(late_vars) <= max_late_ko)

    carbon = inputs.costs.objective(model, inputs.team_paths, venue_choice)
    if maximize:
        model.Maximize(carbon)
    else:
        model.Minimize(carbon)
    return model, venue_choice, carbon


def _solve(inputs, time_limit_seconds, maximize, seed):
    from ortools.sat.python import cp_model

    model, venue_choices, carbon = _build_model(inputs, maximize)
    if seed is not None:
        incumbent = evaluate_assignment(inputs, seed)
        if not incumbent["feasible"]:
            raise ValueError("The starting schedule must pass the 2026 venue audit")
        seed_cost = incumbent["carbon"]["total_kg"]
        model.Add(carbon >= seed_cost if maximize else carbon <= seed_cost)
        for index, venue_id in seed.items():
            model.AddHint(venue_choices[index], inputs.venue_index[venue_id])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(1, int(time_limit_seconds))
    solver.parameters.num_search_workers = 8
    started = time.perf_counter()
    status_code = solver.Solve(model)
    elapsed = time.perf_counter() - started
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        candidate = {m: str(inputs.venues.iloc[solver.Value(choice)]["stadium_id"])
                     for m, choice in venue_choices.items()}
        audit = evaluate_assignment(inputs, candidate)
        if not audit["feasible"] or audit["carbon"]["total_kg"] != solver.Value(carbon):
            raise RuntimeError("Solver output disagrees with the schedule audit")
        return SolverRun(candidate, audit["distance_km"], solver.StatusName(status_code),
                         solver.Value(carbon), round(solver.BestObjectiveBound()), elapsed)
    if seed is None or status_code != cp_model.UNKNOWN:
        raise RuntimeError(f"CP-SAT returned {solver.StatusName(status_code)}")
    return SolverRun(seed, incumbent["distance_km"], "FEASIBLE_INCUMBENT",
                     incumbent["carbon"]["total_kg"], None, elapsed)


def optimize_2026_schedule(inputs: TournamentInputs, time_limit_seconds: int = 20, *,
                           interactive: bool = False, incumbent: SolverRun | None = None,
                           reference: SolverRun | None = None) -> OptimizationResult:
    """Search for low and high scenario emissions under identical booking rules."""
    seed = load_official_openfootball_assignment(inputs)
    original_audit = evaluate_assignment(inputs, seed)
    if not original_audit["feasible"]:
        seed = None
    low_seed = seed
    starting_kg = original_audit["carbon"]["total_kg"] if seed is not None else None
    if incumbent is not None and (starting_kg is None or incumbent.carbon_kg < starting_kg):
        low_seed = incumbent.assignment
        starting_kg = incumbent.carbon_kg
    if low_seed is not None and (not interactive or incumbent is None):
        matches = dict(zip(inputs.schedule.match_id, inputs.schedule.index))
        low_seed = low_seed.copy()
        while True:
            swaps = recommend_single_swaps(inputs, low_seed, limit=1)
            if swaps.empty:
                break
            swap = swaps.iloc[0]
            a, b = matches[swap.match_a], matches[swap.match_b]
            low_seed[a], low_seed[b] = low_seed[b], low_seed[a]
            # On a cold interactive start, seed CP-SAT with one improving swap.
            if interactive:
                break
    # The cockpit shares one CP-SAT budget across both objectives when it
    # has no audited reference. The offline job budgets each solve separately.
    reference_seconds = time_limit_seconds // 2 if interactive and reference is None else 0
    best = _solve(inputs, time_limit_seconds - reference_seconds, maximize=False, seed=low_seed)
    reference_error = None
    if reference is None:
        try:
            reference = _solve(inputs, reference_seconds or time_limit_seconds, maximize=True, seed=seed)
        except RuntimeError as exc:
            reference_error = str(exc)
    return OptimizationResult(high_travel_reference=reference, best_found=best, reference_error=reference_error,
                              search_savings_kg=starting_kg - best.carbon_kg if starting_kg is not None else None)


def check_cp_sat_runtime(timeout_seconds: int = 15) -> tuple[bool, str | None]:
    """Check native OR-Tools loading in a child process so a broken binary cannot kill the UI."""
    try:
        result = subprocess.run(
            [sys.executable, "-c", "from ortools.sat.python import cp_model"],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, f"OR-Tools did not load within {timeout_seconds} seconds."
    except OSError as exc:
        return False, f"Could not start the OR-Tools runtime check: {exc}"

    if result.returncode == 0:
        return True, None

    detail = (result.stderr or result.stdout).strip().splitlines()
    summary = detail[-1] if detail else f"The import process exited with code {result.returncode}."
    return False, summary[:300]


def build_schedule_output(inputs: TournamentInputs, assignment: dict[int, str]) -> pd.DataFrame:
    venues = inputs.venues.set_index("stadium_id")
    output = inputs.schedule.copy()
    output["venue_id"] = [assignment[index] for index in range(len(output))]
    output["host_city"] = output["venue_id"].map(venues["host_city"])
    output["stadium_name"] = output["venue_id"].map(venues["stadium_name_fifa_en"])
    output["regional_cluster"] = output["venue_id"].map(venues["regional_cluster_zone"])
    output["stadium_capacity"] = output["venue_id"].map(venues["stadium_capacity_fifa"])
    return output.drop(columns="kickoff_utc")


def evaluate_assignment(inputs: TournamentInputs, assignment: dict[int, str]) -> dict[str, Any]:
    """Check an assignment against capacity, booking, venue load balance, and portfolio rules."""
    violations: list[str] = []
    if set(assignment) != set(range(len(inputs.schedule))):
        violations.append("Assignment must contain exactly one venue for every match")
        return {"feasible": False, "violations": violations, "distance_km": None, "cross_cluster_groups": 0}

    invalid_ids = sorted(set(assignment.values()) - set(inputs.venue_index))
    if invalid_ids:
        violations.append("Unknown venue IDs: " + ", ".join(invalid_ids))
        return {"feasible": False, "violations": violations, "distance_km": None, "cross_cluster_groups": 0}

    venue_by_id = inputs.venues.set_index("stadium_id")
    conflicts = set()
    for window in inputs.booking_windows:
        for a, b in combinations(window, 2):
            if assignment[a] == assignment[b]:
                conflicts.add((a, b))
    for a, b in sorted(conflicts):
        hours = (inputs.schedule.at[b, "kickoff_utc"] - inputs.schedule.at[a, "kickoff_utc"]).total_seconds() / 3600
        violations.append(f"{inputs.schedule.at[a, 'match_id']} and {inputs.schedule.at[b, 'match_id']}: "
                          f"{assignment[a]} kickoffs are {hours:g} h apart (minimum {inputs.costs.hours} h)")
    group_clusters: dict[str, set[str]] = {}
    venue_counts: dict[str, int] = {vid: 0 for vid in inputs.venue_index}
    late_ko_counts: dict[str, int] = {vid: 0 for vid in inputs.venue_index}
    used_venues = set(assignment.values())
    for index, row in inputs.schedule.iterrows():
        venue_id = assignment[index]
        venue = venue_by_id.loc[venue_id]
        venue_counts[venue_id] += 1
        if any(tag in str(row["round"]).casefold() for tag in ("quarter", "semi", "third", "final")):
            late_ko_counts[venue_id] += 1
        stage = _stage_key(row, index, inputs.opening_match_index)
        floor = inputs.capacity_floors.get(stage, inputs.capacity_floors["group"])
        if int(venue["stadium_capacity_fifa"]) < floor:
            violations.append(f"{row.match_id}: {venue_id} is below the {floor:,}-seat {stage} planning threshold")
        if pd.notna(row["group"]):
            group_clusters.setdefault(str(row["group"]), set()).add(str(venue["regional_cluster_zone"]))

    for vid, cnt in venue_counts.items():
        if cnt < 4 or cnt > 9:
            city = venue_by_id.at[vid, "host_city"]
            violations.append(f"{city} hosts {cnt} matches (policy band is 4–9 matches per host city)")
        if late_ko_counts[vid] > 2:
            city = venue_by_id.at[vid, "host_city"]
            violations.append(f"{city} hosts {late_ko_counts[vid]} late knockout matches (max 2 per city)")

    cross_cluster_groups = sum(1 for group_values in group_clusters.values() if len(group_values) > 1)
    if len(used_venues) < inputs.minimum_venues:
        violations.append(f"Uses {len(used_venues)} venues; the 2026 planning policy requires {inputs.minimum_venues}")

    total_distance = sum(
        inputs.distance_km[inputs.venue_index[assignment[a]]][inputs.venue_index[assignment[b]]]
        for matches in inputs.team_paths.values()
        for a, b in zip(matches, matches[1:])
    )
    return {
        "feasible": not violations,
        "violations": violations,
        "distance_km": int(total_distance),
        "carbon": inputs.costs.ledger(inputs.team_paths, [inputs.venue_index[assignment[m]] for m in range(len(assignment))]),
        "cross_cluster_groups": cross_cluster_groups,
    }


def parse_submitted_assignment(inputs: TournamentInputs, frame: pd.DataFrame) -> dict[int, str]:
    """Read a user schedule keyed by match_id and venue_id, city, or stadium name."""
    if "match_id" not in frame.columns:
        raise ValueError("Uploaded schedules need a match_id column. Download the template to get stable IDs.")
    venue_column = next(
        (
            column
            for column in ("venue_id", "stadium_id", "host_city", "city", "optimized_city", "stadium")
            if column in frame.columns and frame[column].notna().all()
        ),
        None,
    )
    if venue_column is None:
        raise ValueError("Uploaded schedules need venue_id, host_city, city, or stadium values.")
    if frame["match_id"].duplicated().any():
        raise ValueError("Uploaded schedule contains duplicate match_id values")

    venue_lookup: dict[str, str] = {}
    for _, row in inputs.venues.iterrows():
        for column in _VENUE_COLUMNS:
            value = str(row[column]).strip()
            if value and value.casefold() != "nan":
                venue_lookup[value.casefold()] = str(row["stadium_id"])
    id_lookup = {venue_id.casefold(): venue_id for venue_id in inputs.venue_index}
    expected = set(inputs.schedule["match_id"])
    uploaded = set(frame["match_id"].astype(str))
    if expected != uploaded:
        missing = sorted(expected - uploaded)
        extra = sorted(uploaded - expected)
        raise ValueError(f"Uploaded match IDs do not match the 2026 fixture (missing {len(missing)}, extra {len(extra)})")

    supplied = frame.set_index("match_id")
    fixture = inputs.schedule.set_index("match_id")
    for field in ("match_date", "match_time", "team1", "team2", "round", "group"):
        if field in supplied:
            values = supplied[field].dropna().astype(str).str.strip()
            if not values.eq(fixture.loc[values.index, field].astype(str)).all():
                raise ValueError(f"Uploaded {field} differs from the fixed 2026 fixtures. Only venues may change.")

    match_index = dict(zip(inputs.schedule["match_id"], range(len(inputs.schedule))))
    assignment: dict[int, str] = {}
    for row in frame[["match_id", venue_column]].itertuples(index=False, name=None):
        match_id, raw_venue = str(row[0]), str(row[1]).strip()
        venue_id = id_lookup.get(raw_venue.casefold(), venue_lookup.get(raw_venue.casefold()))
        if venue_id is None:
            raise ValueError(f"Unknown venue value {raw_venue!r} for {match_id}")
        assignment[match_index[match_id]] = venue_id
    return assignment


def score_submitted_schedule(submitted: int, reference: int, best_found: int) -> float | None:
    """Return a 0-100 relative score against a feasible high-travel reference and best found."""
    denominator = reference - best_found
    if denominator <= 0 or submitted < best_found or submitted > reference:
        return None
    return max(0.0, min(100.0, 100 * (reference - submitted) / denominator))


def team_travel_breakdown(inputs: TournamentInputs, assignment: dict[int, str]) -> pd.DataFrame:
    rows = []
    for team, matches in inputs.team_paths.items():
        distance = sum(
            inputs.distance_km[inputs.venue_index[assignment[a]]][inputs.venue_index[assignment[b]]]
            for a, b in zip(matches, matches[1:])
        )
        rows.append({"team": team, "travel_legs": max(0, len(matches) - 1), "team_geodesic_km": distance})
    return pd.DataFrame(rows).sort_values("team_geodesic_km", ascending=False).reset_index(drop=True)


def _swap_tier(row: pd.Series, match_index: int, opening_index: int) -> str:
    if match_index == opening_index:
        return "opening"
    if pd.notna(row["group"]):
        return "group"
    return str(row["round"]).strip().casefold()


def recommend_single_swaps(inputs: TournamentInputs, assignment: dict[int, str], limit: int = 10) -> pd.DataFrame:
    """Suggest same-stage two-match venue swaps that reduce team travel emissions under the booking rules."""
    current = evaluate_assignment(inputs, assignment)
    if not current["feasible"]:
        return pd.DataFrame()

    n_matches = len(inputs.schedule)

    match_ids = inputs.schedule["match_id"].tolist()
    tiers = [_swap_tier(inputs.schedule.iloc[i], i, inputs.opening_match_index) for i in range(n_matches)]
    stages = [_stage_key(inputs.schedule.iloc[i], i, inputs.opening_match_index) for i in range(n_matches)]
    floors = [inputs.capacity_floors.get(st, inputs.capacity_floors["group"]) for st in stages]
    caps = inputs.venues["stadium_capacity_fifa"].astype(int).tolist()
    cities = inputs.venues["host_city"].tolist()

    # Precompute team match indices touching each match + active venue indices per date
    match_v_idx = [inputs.venue_index[assignment[i]] for i in range(n_matches)]
    neighbours = [set() for _ in range(n_matches)]
    for window in inputs.booking_windows:
        for a, b in combinations(window, 2):
            neighbours[a].add(b)
            neighbours[b].add(a)
    paths = inputs.team_paths
    teams_by_match = [{inputs.schedule.at[m, "team1"], inputs.schedule.at[m, "team2"]}
                      for m in range(n_matches)]

    suggestions = []
    for first, second in combinations(range(n_matches), 2):
        if tiers[first] != tiers[second] or tiers[first] == "opening":
            continue
        va, vb = match_v_idx[first], match_v_idx[second]
        if va == vb:
            continue
        if caps[vb] < floors[first] or caps[va] < floors[second]:
            continue
        if any(match_v_idx[m] == vb for m in neighbours[first] - {second}):
            continue
        if any(match_v_idx[m] == va for m in neighbours[second] - {first}):
            continue
        changed = match_v_idx.copy()
        changed[first], changed[second] = vb, va
        affected = {t: paths[t] for t in teams_by_match[first] | teams_by_match[second]}
        before = inputs.costs.ledger(affected, match_v_idx)["total_kg"]
        after = inputs.costs.ledger(affected, changed)["total_kg"]
        if before > after:
            saved_km = sum(inputs.distance_km[match_v_idx[a]][match_v_idx[b]] -
                           inputs.distance_km[changed[a]][changed[b]]
                           for path in affected.values() for a, b in zip(path, path[1:]))
            suggestions.append({
                "carbon_kg_saved": before - after,
                "stage": tiers[first].title(),
                "match_a": match_ids[first],
                "match_b": match_ids[second],
                "from_city_a": cities[va],
                "to_city_a": cities[vb],
                "from_city_b": cities[vb],
                "to_city_b": cities[va],
                "team_travel_km_saved": int(saved_km),
            })

    if not suggestions:
        return pd.DataFrame()
    return (
        pd.DataFrame(suggestions)
        .sort_values("carbon_kg_saved", ascending=False)
        .head(limit)
        .reset_index(drop=True)
    )


def load_saved_run(inputs: TournamentInputs, csv_path: Path) -> SolverRun | None:
    try:
        frame = pd.read_csv(csv_path)
        assignment = parse_submitted_assignment(inputs, frame)
        ev = evaluate_assignment(inputs, assignment)
        if not ev["feasible"] or ev["distance_km"] is None:
            return None
        return SolverRun(
            assignment=assignment,
            distance_km=int(ev["distance_km"]),
            status="SAVED_FEASIBLE",
            carbon_kg=ev["carbon"]["total_kg"],
            best_bound_kg=None,
            solve_seconds=0.0,
        )
    except (OSError, ValueError, KeyError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Allocate 2026 matches to host venues with CP-SAT")
    parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT)
    parser.add_argument("--time-limit-seconds", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results/schedule_optimizer")
    args = parser.parse_args()

    inputs = load_2026_inputs(args.project_root)
    incumbent = load_saved_run(inputs, args.output_dir / "optimized_schedule.csv")
    result = optimize_2026_schedule(inputs, args.time_limit_seconds, incumbent=incumbent)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "objective": "Team travel from home, between matches and back home, kg CO2e",
        "scenario": inputs.costs.assumptions,
        "time_limit_seconds_per_solve": args.time_limit_seconds,
        "reconstructed": evaluate_assignment(inputs, load_official_openfootball_assignment(inputs)),
        "reference_error": result.reference_error,
        "schedules": {},
    }
    for name, run in (("optimized_schedule", result.best_found),
                      ("high_travel_reference", result.high_travel_reference)):
        path = args.output_dir / f"{name}.csv"
        if run is None:
            path.unlink(missing_ok=True)
            continue
        csv_bytes = build_schedule_output(inputs, run.assignment).to_csv(index=False).encode("utf-8")
        path.write_bytes(csv_bytes)
        report["schedules"][path.name] = {
            "event_impact": event_impact(report["reconstructed"]["carbon"]["team_kg"], run.carbon_kg),
            "sha256": hashlib.sha256(csv_bytes).hexdigest(),
            "status": run.status,
            "best_bound_kg": run.best_bound_kg,
            "relative_gap": run.relative_gap,
            "solve_seconds": run.solve_seconds,
            **evaluate_assignment(inputs, run.assignment),
        }
        print(f"{name}: {run.distance_km:,} inter-match km, {run.carbon_kg:,} kg CO2e ({run.status})")
    (args.output_dir / "run_summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Schedules written to {args.output_dir}")


if __name__ == "__main__":
    main()
