"""HTTP API and static UI server for the 3-Model FIFA Carbon & Bid Planner.

Exposes clean JSON APIs for:
  - Model 1 (Mode A): Schedule Carbon Auditor (/api/optimizer, /api/optimize, /api/audit-official, /api/audit-upload, /api/spectator-mc)
  - Model 2 (Mode B): National Tournament Architect (/api/planner)
  - Model 3 (Mode C): Global Bid Ranker (/api/bids)

Runs directly on Python 3.14+ stdlib HTTP + OR-Tools CP-SAT without external web frameworks.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import threading
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

from src.models.spectator_model import (
    AVG_DOMESTIC_AIR_KM,
    AVG_GROUND_KM,
    AVG_INTL_DISTANCE_KM,
    DOMESTIC_AIR_FACTOR,
    DOMESTIC_AIR_FAN_PCT,
    DOMESTIC_GROUND_FAN_PCT,
    GROUND_FACTOR,
    INTERNATIONAL_FAN_PCT,
    INTL_AIR_FACTOR,
    ROUND_TRIP_MULTIPLIER,
)
from src.optimization.travel import TravelCosts, constrain_bookings, recovery_windows
from src.optimization.schedule_auditor import (
    INTERACTIVE_SEARCH_SECONDS,
    OptimizationResult,
    SolverRun,
    TournamentInputs,
    build_schedule_output,
    evaluate_assignment,
    load_2026_inputs,
    load_official_openfootball_assignment,
    optimize_2026_schedule,
    parse_submitted_assignment,
    recommend_single_swaps,
    score_submitted_schedule,
    team_travel_breakdown,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_INDEX = PROJECT_ROOT / "app/static/index.html"
VERIFIED_VENUES_2026_PATH = (
    PROJECT_ROOT / "Collection/FIFA_Raw_Package/02_Stadiums/wc2026_stadium_metadata_verified.csv"
)
HIST_STADIUMS_PATH = (
    PROJECT_ROOT
    / "Collection/FIFA_Raw_Package/02_Stadiums/historical_stadiums/wc_historical_stadiums.csv"
)
OPENFLIGHTS_AIRPORTS_PATH = (
    PROJECT_ROOT / "Collection/FIFA_Raw_Package/03_Airports/openflights_airports.dat"
)
AIRPORT_SURFACE_PATH = (
    PROJECT_ROOT
    / "Collection/FIFA_Raw_Package/04_Transport_Networks/stadium_airport_surface_distances.csv"
)
GRID_OWID_PATH = (
    PROJECT_ROOT
    / "Collection/FIFA_Raw_Package/09_Stadium_Operations/"
    / "grid_electricity_carbon_intensities_owid.csv"
)
REF_VENUES_2010_2026_PATH = PROJECT_ROOT / "data/reference/dim_worldcup_venues_2010_2026.csv"
_SOLVER_SEMAPHORE = threading.BoundedSemaphore(2)
_VALID_BALANCE_MODES = {"balanced", "compact"}
_GERMANY_COMMERCIAL_IATA = {
    "WC2006_VEN_01": "SXF",  # Berlin Brandenburg / Schonefeld (replaces closed TXL)
    "WC2006_VEN_02": "DTM",
    "WC2006_VEN_03": "MUC",
    "WC2006_VEN_04": "STR",
    "WC2006_VEN_05": "DUS",  # Dusseldorf Intl (replaces Essen GA field ESS)
    "WC2006_VEN_06": "HAM",  # Hamburg Intl (replaces Airbus runway XFW)
    "WC2006_VEN_07": "FRA",
    "WC2006_VEN_08": "CGN",
    "WC2006_VEN_09": "HAJ",
    "WC2006_VEN_10": "LEJ",
    "WC2006_VEN_11": "SCN",  # Saarbrucken commercial airport (replaces Ramstein Air Base RMS)
    "WC2006_VEN_12": "NUE",
}

_FORMAT_TEMPLATES: dict[str, dict[str, Any]] = {
    "48_104": {
        "label": "48 Teams / 104 Matches (FIFA 2026 Format)",
        "teams": 48,
        "groups": 12,
        "group_matches": 72,
        "ko_matches": 32,
        "total_matches": 104,
        "recommended_k": 16,
    },
    "32_64": {
        "label": "32 Teams / 64 Matches (Classic Format)",
        "teams": 32,
        "groups": 8,
        "group_matches": 48,
        "ko_matches": 16,
        "total_matches": 64,
        "recommended_k": 12,
    },
    "16_32": {
        "label": "16 Teams / 32 Matches (Regional Format)",
        "teams": 16,
        "groups": 4,
        "group_matches": 24,
        "ko_matches": 8,
        "total_matches": 32,
        "recommended_k": 6,
    },
}

_COUNTRY_SPECS: dict[str, dict[str, Any]] = {
    "USA_CAN_MEX": {
        "label": "North America '26 (USA + CAN + MEX)",
        "short_label": "N. America '26",
        "source": "wc2026_stadium_metadata_verified.csv",
        "pool_scope": "Official 2026 Pool (16)",
        "grid_gco2_kwh": 352.6,  # Overwritten dynamically from GRID_OWID_PATH
        "rail_share_pct": 13.0,
        "evidence": "FIFA 2026 + OWID 2024",
        "geo_scope": "north america",
    },
    "USA": {
        "label": "United States (11 Verified 2026 Stadiums)",
        "short_label": "United States",
        "source": "wc2026_stadium_metadata_verified.csv",
        "pool_scope": "Partial 2026 US Pool (11)",
        "grid_gco2_kwh": 372.5,
        "rail_share_pct": 12.0,
        "evidence": "FIFA 2026 + OWID 2024",
        "geo_scope": "usa",
    },
    "Germany": {
        "label": "Germany (12 Verified 2006 Stadiums)",
        "short_label": "Germany",
        "source": "wc_historical_stadiums.csv",
        "pool_scope": "32-Team Pool (12)",
        "grid_gco2_kwh": 355.0,
        "rail_share_pct": 55.0,
        "evidence": "FIFA 2006 + OWID/Ember",
        "geo_scope": "europe",
    },
    "Brazil": {
        "label": "Brazil (12 Verified 2014 Stadiums)",
        "short_label": "Brazil",
        "source": "wc_historical_stadiums.csv",
        "pool_scope": "32-Team Pool (12)",
        "grid_gco2_kwh": 95.0,
        "rail_share_pct": 8.6,
        "evidence": "FIFA 2014 + OWID/Ember",
        "geo_scope": "south america",
    },
    "Russia": {
        "label": "Russia (12 Verified 2018 Stadiums)",
        "short_label": "Russia",
        "source": "wc_historical_stadiums.csv",
        "pool_scope": "32-Team Pool (12)",
        "grid_gco2_kwh": 445.0,
        "rail_share_pct": 52.3,
        "evidence": "FIFA 2018 + OWID/Ember",
        "geo_scope": "europe",
    },
    "South Africa": {
        "label": "South Africa (10 Verified 2010 Stadiums)",
        "short_label": "South Africa",
        "source": "wc_historical_stadiums.csv",
        "pool_scope": "32-Team Pool (10)",
        "grid_gco2_kwh": 695.0,
        "rail_share_pct": 15.0,
        "evidence": "FIFA 2010 + OWID/Ember",
        "geo_scope": "africa",
    },
    "Qatar": {
        "label": "Qatar (8 Verified 2022 Stadiums)",
        "short_label": "Qatar",
        "source": "wc_historical_stadiums.csv",
        "pool_scope": "32-Team Pool (8)",
        "grid_gco2_kwh": 590.0,
        "rail_share_pct": 53.4,
        "evidence": "FIFA 2022 + OWID/Ember",
        "geo_scope": "asia",
    },
}


@lru_cache(maxsize=1)
def _load_owid_grid_map() -> dict[str, float]:
    if not GRID_OWID_PATH.is_file():
        return {}
    df = pd.read_csv(GRID_OWID_PATH)
    return {
        str(row.iso_code).strip().upper(): float(row.grid_carbon_intensity_g_co2e_kwh)
        for row in df.itertuples()
    }


def _country_grid_gco2(code: str, pool: list[dict[str, Any]]) -> float:
    owid = _load_owid_grid_map()
    if code == "USA" and "USA" in owid:
        return round(owid["USA"], 1)
    if code == "USA_CAN_MEX" and {"USA", "CAN", "MEX"}.issubset(owid):
        iso_map = {"USA": owid["USA"], "Canada": owid["CAN"], "Mexico": owid["MEX"]}
        vals = [iso_map.get(v["country"], owid["USA"]) for v in pool]
        return round(float(np.mean(vals)), 1)
    return float(_COUNTRY_SPECS[code]["grid_gco2_kwh"])


class CockpitState:
    """In-memory state initialized lazily with thread synchronization."""

    def __init__(self, project_root: Path = PROJECT_ROOT) -> None:
        self.project_root = project_root
        self._lock = threading.RLock()
        self._inputs: TournamentInputs | None = None
        self.best_run: SolverRun | None = None
        self.ref_run: SolverRun | None = None
        self.reference_error: str | None = None

    @property
    def inputs(self) -> TournamentInputs:
        with self._lock:
            if self._inputs is None:
                self._inputs = load_2026_inputs(self.project_root)
                self._hydrate_saved_runs()
            return self._inputs

    def _hydrate_saved_runs(self) -> None:
        assert self._inputs is not None
        directory = self.project_root / "results/schedule_optimizer"
        self.best_run = _run_from_saved_csv(self._inputs, directory / "optimized_schedule.csv")
        self.ref_run = _run_from_saved_csv(self._inputs, directory / "high_travel_reference.csv")


def _run_from_saved_csv(inputs: TournamentInputs, csv_path: Path) -> SolverRun | None:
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


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


@lru_cache(maxsize=1)
def _load_openflights_iata() -> tuple[np.ndarray, np.ndarray, list[str], list[str], dict[str, tuple[str, float, float]]]:
    cols = [
        "airport_id", "name", "city", "country", "iata", "icao",
        "lat", "lon", "alt", "tz", "dst", "tzdb", "type", "source",
    ]
    df = pd.read_csv(OPENFLIGHTS_AIRPORTS_PATH, header=None, names=cols, na_values="\\N")
    df = df[df["iata"].notna() & (df["iata"].astype(str).str.len() == 3) & df["lat"].notna() & df["lon"].notna()]
    by_iata: dict[str, tuple[str, float, float]] = {}
    for row in df.itertuples():
        code = str(row.iata).strip().upper()
        if code not in by_iata:
            by_iata[code] = (str(row.name), float(row.lat), float(row.lon))
    return (
        df["lat"].astype(float).to_numpy(),
        df["lon"].astype(float).to_numpy(),
        df["iata"].astype(str).tolist(),
        df["name"].astype(str).tolist(),
        by_iata,
    )


def _nearest_airport(lat: float, lon: float) -> tuple[str, str, float]:
    lats, lons, iatas, names, _ = _load_openflights_iata()
    lat_r = math.radians(lat)
    dlat = np.radians(lats - lat)
    dlon = np.radians(lons - lon)
    a = np.sin(dlat / 2) ** 2 + math.cos(lat_r) * np.cos(np.radians(lats)) * np.sin(dlon / 2) ** 2
    dists = 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    idx = int(np.argmin(dists))
    return iatas[idx], names[idx], round(float(dists[idx]), 1)


def _resolve_commercial_airport(
    sid: str,
    country_name: str,
    city_name: str,
    lat: float,
    lon: float,
    ref_airports: list[tuple[str, float, float, str]],
) -> tuple[str, str, float]:
    _, _, _, _, by_iata = _load_openflights_iata()
    if sid in _GERMANY_COMMERCIAL_IATA:
        code = _GERMANY_COMMERCIAL_IATA[sid]
        if code in by_iata:
            ap_name, ap_lat, ap_lon = by_iata[code]
            label = "BER / " + ap_name if code == "SXF" else ap_name
            return ("BER" if code == "SXF" else code), label, round(_haversine_km(lat, lon, ap_lat, ap_lon), 1)
    best_match = None
    best_dist = float("inf")
    for ref_country, rlat, rlon, riata in ref_airports:
        if ref_country == country_name:
            d = _haversine_km(lat, lon, rlat, rlon)
            if d < best_dist:
                best_dist = d
                best_match = riata
    if best_match and best_dist <= 30.0 and best_match in by_iata:
        ap_name, ap_lat, ap_lon = by_iata[best_match]
        return best_match, ap_name, round(_haversine_km(lat, lon, ap_lat, ap_lon), 1)
    return _nearest_airport(lat, lon)


@lru_cache(maxsize=1)
def _load_country_stadium_pools() -> dict[str, list[dict[str, Any]]]:
    """Build verified stadium pools keyed by country/coalition code with commercial gateway airports."""
    v26 = pd.read_csv(VERIFIED_VENUES_2026_PATH)
    surf = pd.read_csv(AIRPORT_SURFACE_PATH) if AIRPORT_SURFACE_PATH.is_file() else pd.DataFrame()
    surf_map: dict[str, tuple[str, str, float]] = {}
    if not surf.empty:
        prim = surf[surf["is_primary"] == True].drop_duplicates(subset=["stadium_id"])  # noqa: E712
        for row in prim.itertuples():
            surf_map[str(row.stadium_id)] = (
                str(row.iata_code),
                str(row.airport_name),
                round(float(row.stadium_to_airport_distance_km), 1),
            )

    ref_airports: list[tuple[str, float, float, str]] = []
    if REF_VENUES_2010_2026_PATH.is_file():
        ref_df = pd.read_csv(REF_VENUES_2010_2026_PATH)
        for row in ref_df.itertuples():
            if pd.notna(row.airport_iata):
                ref_airports.append((str(row.country), float(row.venue_lat), float(row.venue_lon), str(row.airport_iata).strip().upper()))

    pools: dict[str, list[dict[str, Any]]] = {"USA_CAN_MEX": [], "USA": []}
    for row in v26.itertuples():
        sid = str(row.stadium_id)
        iata, ap_name, ap_km = surf_map.get(sid) or _nearest_airport(float(row.latitude), float(row.longitude))
        rec = {
            "stadium_id": sid,
            "stadium_name": str(row.stadium_name_commercial),
            "host_city": str(row.host_city),
            "country": str(row.host_country),
            "capacity": int(row.stadium_capacity_fifa),
            "lat": float(row.latitude),
            "lon": float(row.longitude),
            "airport_iata": iata,
            "airport_name": ap_name,
            "airport_km": ap_km,
            "cluster": str(row.regional_cluster_zone),
            "verification": "VERIFIED 2026 NET",
        }
        pools["USA_CAN_MEX"].append(rec)
        if str(row.host_country) == "USA":
            pools["USA"].append(rec)

    hist = pd.read_csv(HIST_STADIUMS_PATH)
    for country_name in ("Germany", "Brazil", "Russia", "South Africa", "Qatar"):
        sub = hist[hist["host_country"] == country_name]
        items: list[dict[str, Any]] = []
        for row in sub.itertuples():
            sid = str(row.stadium_id)
            lat, lon = float(row.latitude), float(row.longitude)
            iata, ap_name, ap_km = _resolve_commercial_airport(
                sid, country_name, str(row.host_city), lat, lon, ref_airports
            )
            items.append({
                "stadium_id": sid,
                "stadium_name": str(row.stadium_name_current),
                "host_city": str(row.host_city),
                "country": country_name,
                "capacity": int(row.capacity_tournament),
                "lat": lat,
                "lon": lon,
                "airport_iata": iata,
                "airport_name": ap_name,
                "airport_km": ap_km,
                "cluster": _assign_geo_hub(lat, lon, country_name),
                "verification": str(row.verification_status),
            })
        pools[country_name] = items
    return pools


def _assign_geo_hub(lat: float, lon: float, country: str) -> str:
    if country in ("USA", "USA_CAN_MEX"):
        return "West" if lon < -110 else ("Central" if lon < -88 else "East")
    if country == "Brazil":
        return "North/NE" if lat > -14 else ("Central" if lon < -45 else "South/SE")
    if country == "Germany":
        return "North" if lat > 51.8 else ("West/Central" if lat > 49.6 else "South")
    if country == "Russia":
        return "West/Baltic" if lon < 38 else ("Central/Volga" if lon < 46 else "East/Ural")
    if country == "South Africa":
        return "Gauteng/North" if lat > -27.5 else "Coastal/South"
    return "Doha Metro"


def _stage_bucket(round_name: str, group_val: Any) -> str:
    if pd.notna(group_val) and str(group_val).strip():
        return "Group Stage"
    low = str(round_name).strip().casefold()
    if "round of 32" in low or "round of 16" in low:
        return "R32 / R16"
    return "QF / SF / Final"


def _city_stage_load(inputs: TournamentInputs, assignment: dict[int, str]) -> list[dict[str, Any]]:
    venues_idx = inputs.venues.set_index("stadium_id")
    counts: dict[str, dict[str, Any]] = {}
    for _, row in inputs.venues.iterrows():
        counts[str(row["host_city"])] = {
            "host_city": str(row["host_city"]),
            "stadium_id": str(row["stadium_id"]),
            "cluster": str(row["regional_cluster_zone"]),
            "capacity": int(row["stadium_capacity_fifa"]),
            "group_matches": 0,
            "early_ko_matches": 0,
            "late_ko_matches": 0,
            "total": 0,
        }
    for idx, row in inputs.schedule.iterrows():
        vid = assignment[idx]
        city = str(venues_idx.at[vid, "host_city"])
        bucket = _stage_bucket(row["round"], row["group"])
        if bucket == "Group Stage":
            counts[city]["group_matches"] += 1
        elif bucket == "R32 / R16":
            counts[city]["early_ko_matches"] += 1
        else:
            counts[city]["late_ko_matches"] += 1
        counts[city]["total"] += 1
    return sorted(counts.values(), key=lambda x: (-x["total"], x["host_city"]))


def _team_itinerary_paths(inputs: TournamentInputs, assignment: dict[int, str]) -> dict[str, list[dict[str, Any]]]:
    venues_idx = inputs.venues.set_index("stadium_id")
    out: dict[str, list[dict[str, Any]]] = {}
    for team, matches in inputs.team_paths.items():
        legs = []
        for pos, m_idx in enumerate(matches):
            row = inputs.schedule.iloc[m_idx]
            vid = assignment[m_idx]
            v = venues_idx.loc[vid]
            prev_vid = assignment[matches[pos - 1]] if pos > 0 else None
            leg_km = (
                inputs.distance_km[inputs.venue_index[prev_vid]][inputs.venue_index[vid]]
                if prev_vid is not None
                else 0
            )
            rest_hours = (
                round(
                    (row["kickoff_utc"] - inputs.schedule.iloc[matches[pos - 1]]["kickoff_utc"]).total_seconds()
                    / 3600,
                    1,
                )
                if pos > 0
                else None
            )
            opponent = row["team2"] if str(row["team1"]) == team else row["team1"]
            legs.append({
                "match_id": str(row["match_id"]),
                "match_date": str(row["match_date"]),
                "round": str(row["round"]),
                "opponent": str(opponent),
                "venue_id": vid,
                "host_city": str(v["host_city"]),
                "cluster": str(v["regional_cluster_zone"]),
                "lat": float(v["latitude"]),
                "lon": float(v["longitude"]),
                "leg_km": int(leg_km),
                "rest_hours": rest_hours,
            })
        out[team] = legs
    return out


def build_optimizer_payload(state: CockpitState, include_swaps: bool = False, *,
                            submitted_assignment=None, submitted_label=None,
                            original_only: bool = False) -> dict[str, Any]:
    """Model 1 payload: Schedule Carbon Auditor state, team paths, city loads, and swaps."""
    with state._lock:
        inputs = state.inputs
        best = None if original_only else state.best_run
        ref = None if original_only else state.ref_run
        ref_err = None if original_only else state.reference_error

    official = load_official_openfootball_assignment(inputs)
    active_assignment = best.assignment if best is not None else submitted_assignment
    if active_assignment is None:
        active_assignment = official

    active_schedule = build_schedule_output(inputs, active_assignment)
    active_schedule["match_date"] = active_schedule["match_date"].astype(str)
    active_schedule["group"] = active_schedule["group"].fillna("")

    merged_teams = team_travel_breakdown(inputs, active_assignment).copy()
    if best is not None and submitted_assignment is None:
        baseline = team_travel_breakdown(inputs, official).set_index("team")["team_geodesic_km"]
        merged_teams["original_km"] = merged_teams["team"].map(baseline)
    submitted_eval: dict[str, Any] | None = None
    submitted_score: float | None = None
    swaps_list: list[dict[str, Any]] = []

    if submitted_assignment is not None:
        submitted_eval = evaluate_assignment(inputs, submitted_assignment)
        if (
            submitted_eval["feasible"]
            and best is not None
            and ref is not None
            and submitted_eval["distance_km"] is not None
        ):
            submitted_score = score_submitted_schedule(
                submitted_eval["carbon"]["total_kg"], ref.carbon_kg, best.carbon_kg
            )
        sub_df = team_travel_breakdown(inputs, submitted_assignment).rename(
            columns={"team_geodesic_km": "submitted_km"}
        )
        merged_teams = merged_teams.merge(sub_df[["team", "submitted_km"]], on="team", how="left")
        merged_teams["delta_km"] = merged_teams["submitted_km"] - merged_teams["team_geodesic_km"]
        if include_swaps and submitted_eval["feasible"]:
            swaps_df = recommend_single_swaps(inputs, submitted_assignment, limit=10)
            if not swaps_df.empty:
                swaps_list = swaps_df.to_dict(orient="records")

    venue_counts = (
        active_schedule.groupby(["venue_id", "host_city", "regional_cluster", "stadium_name"], as_index=False)
        .size()
        .rename(columns={"size": "matches"})
    )
    venue_map_df = inputs.venues[
        ["stadium_id", "host_city", "host_country", "latitude", "longitude", "regional_cluster_zone", "stadium_capacity_fifa"]
    ].merge(venue_counts, left_on=["stadium_id", "host_city"], right_on=["venue_id", "host_city"], how="left")
    venue_map_df["matches"] = venue_map_df["matches"].fillna(0).astype(int)

    official_audit = evaluate_assignment(inputs, official)
    active_carbon = (official_audit if active_assignment == official else evaluate_assignment(inputs, active_assignment))["carbon"]
    return {
        "warnings": list(inputs.data_warnings),
        "minimum_rest_hours": inputs.minimum_rest_hours,
        "minimum_venues": inputs.minimum_venues,
        "scenario": inputs.costs.assumptions,
        "active_carbon": active_carbon,
        "official_carbon": official_audit["carbon"],
        "official_feasible": official_audit["feasible"],
        "official_2026_km": official_audit["distance_km"],
        "official_team_co2e_tonnes": official_audit["carbon"]["team_kg"] / 1000,
        "best_team_co2e_tonnes": active_carbon["team_kg"] / 1000 if best else None,
        "best": {
            "distance_km": best.distance_km,
            "status": best.status,
            "carbon_kg": best.carbon_kg,
            "best_bound_kg": best.best_bound_kg,
            "relative_gap": best.relative_gap,
            "solve_seconds": round(best.solve_seconds, 2),
        }
        if best is not None
        else None,
        "reference": {
            "distance_km": ref.distance_km,
            "status": ref.status,
            "carbon_kg": ref.carbon_kg,
            "best_bound_kg": ref.best_bound_kg,
            "relative_gap": ref.relative_gap,
            "solve_seconds": round(ref.solve_seconds, 2),
        }
        if ref is not None
        else None,
        "reference_error": ref_err,
        "submitted": {
            "label": submitted_label,
            "carbon": submitted_eval["carbon"],
            "feasible": submitted_eval["feasible"],
            "violations": submitted_eval["violations"],
            "cross_cluster_groups": submitted_eval.get("cross_cluster_groups", 0),
            "distance_km": submitted_eval["distance_km"],
            "score_0_100": round(submitted_score, 1) if submitted_score is not None else None,
        }
        if submitted_eval is not None
        else None,
        "swaps": swaps_list,
        "venue_map": venue_map_df.to_dict(orient="records"),
        "city_stage_load": _city_stage_load(inputs, active_assignment),
        "team_breakdown": merged_teams.to_dict(orient="records"),
        "team_itineraries": _team_itinerary_paths(inputs, active_assignment),
        "schedule_rows": active_schedule[
            [
                "match_id", "match_date", "match_time", "round", "group",
                "team1", "team2", "venue_id", "host_city", "stadium_name",
                "regional_cluster", "stadium_capacity",
            ]
        ].to_dict(orient="records"),
    }


def compute_spectator_mc(total_fans: int = 6_810_966, n_iterations: int = 10_000, matches_per_visitor: float = 2.0) -> dict[str, Any]:
    """Model 1 spectator demand & Monte Carlo uncertainty ledger."""
    n_iterations = max(500, min(25_000, int(n_iterations)))
    total_fans = max(3_000_000, min(8_500_000, int(total_fans)))

    if not math.isfinite(matches_per_visitor) or matches_per_visitor < 1:
        raise ValueError("Matches per visitor must be finite and at least one")
    unique_visitors = round(total_fans / matches_per_visitor)
    ground_pkm_factor = GROUND_FACTOR / 1.6  # Convert DEFRA per-vehicle car factor cleanly to per-passenger at 1.6 occupancy
    segs_spec = [
        ("International Air", INTERNATIONAL_FAN_PCT, AVG_INTL_DISTANCE_KM, INTL_AIR_FACTOR),
        ("Domestic Air", DOMESTIC_AIR_FAN_PCT, AVG_DOMESTIC_AIR_KM, DOMESTIC_AIR_FACTOR),
        ("Ground / Rail", DOMESTIC_GROUND_FAN_PCT, AVG_GROUND_KM, ground_pkm_factor),
    ]
    segments = []
    for name, pct, dist_km, factor in segs_spec:
        count = int(unique_visitors * pct)
        co2_tonnes = (count * dist_km * factor * ROUND_TRIP_MULTIPLIER) / 1000.0
        segments.append({
            "segment": name,
            "spectator_count": count,
            "fan_pct": round(pct * 100, 1),
            "avg_distance_km": dist_km,
            "factor_kg_per_km": factor,
            "total_co2e_mt": round(co2_tonnes / 1e6, 4),
        })
    total_mt = sum(s["total_co2e_mt"] for s in segments)
    for s in segments:
        s["co2_share_pct"] = round(100.0 * s["total_co2e_mt"] / total_mt, 1) if total_mt > 0 else 0.0

    rng = np.random.default_rng(42)
    intl_pct = rng.uniform(0.30, 0.40, size=n_iterations)
    dom_air_pct = rng.uniform(0.45, 0.58, size=n_iterations)
    ground_pct = 1.0 - intl_pct - dom_air_pct
    mask = ground_pct < 0
    ground_pct = np.where(mask, 0.05, ground_pct)
    dom_air_pct = np.where(mask, 1.0 - intl_pct - 0.05, dom_air_pct)

    fans = np.maximum(rng.normal(float(unique_visitors), unique_visitors * 0.05, size=n_iterations), 0.0)
    intl_dist = rng.triangular(6800, 8500, 10200, size=n_iterations)
    dom_dist = rng.triangular(1760, 2200, 2640, size=n_iterations)
    grd_dist = rng.triangular(280, 350, 420, size=n_iterations)

    mc_mt = (
        fans
        * (
            intl_pct * intl_dist * INTL_AIR_FACTOR
            + dom_air_pct * dom_dist * DOMESTIC_AIR_FACTOR
            + ground_pct * grd_dist * ground_pkm_factor
        )
        * ROUND_TRIP_MULTIPLIER
        / 1e9
    )
    hist_counts, hist_edges = np.histogram(mc_mt, bins=36)
    bin_centers = [round(float((hist_edges[i] + hist_edges[i + 1]) / 2.0), 3) for i in range(len(hist_counts))]

    return {
        "total_fans_input": total_fans,
        "unique_visitors": unique_visitors,
        "matches_per_visitor": matches_per_visitor,
        "n_iterations": n_iterations,
        "point_total_mt": round(total_mt, 3),
        "segments": segments,
        "summary": {
            "mean_mt": round(float(np.mean(mc_mt)), 3),
            "median_mt": round(float(np.median(mc_mt)), 3),
            "std_mt": round(float(np.std(mc_mt)), 3),
            "ci_low_mt": round(float(np.percentile(mc_mt, 2.5)), 3),
            "ci_high_mt": round(float(np.percentile(mc_mt, 97.5)), 3),
        },
        "histogram": {"centers": bin_centers, "counts": [int(c) for c in hist_counts]},
    }


def _generate_template_fixtures(template_key: str) -> tuple[list[dict[str, Any]], dict[str, list[int]]]:
    """Generate a realistic tournament cadence with staggered group matchdays and knockout spacing."""
    spec = _FORMAT_TEMPLATES.get(template_key, _FORMAT_TEMPLATES["32_64"])
    n_groups = int(spec["groups"])
    start_day = date(2026, 6, 11)
    matches: list[dict[str, Any]] = []
    team_paths: dict[str, list[int]] = {}

    match_num = 1
    day_spread = 6 if n_groups >= 8 else 4
    for g_idx in range(n_groups):
        grp = f"Group {chr(65 + g_idx)}"
        t_names = [f"{grp[-1]}{i}" for i in range(1, 5)]
        pairings = [(0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (1, 2)]
        for leg_day_offset, (a, b) in zip([0, 0, 5, 5, 10, 10], pairings):
            m_date = start_day + timedelta(days=leg_day_offset + (g_idx % day_spread))
            idx = len(matches)
            t1, t2 = t_names[a], t_names[b]
            matches.append({
                "match_id": f"P{match_num:03d}",
                "match_date": m_date.isoformat(),
                "round": "Group Stage",
                "group": grp,
                "team1": t1,
                "team2": t2,
                "stage_priority": 1 if match_num == 1 else 0,
            })
            team_paths.setdefault(t1, []).append(idx)
            team_paths.setdefault(t2, []).append(idx)
            match_num += 1

    advancers = [f"{chr(65 + g)}1" for g in range(n_groups)] + [f"{chr(65 + g)}2" for g in range(n_groups)]
    if spec["ko_matches"] == 32:
        advancers.extend([f"{chr(65 + g)}3" for g in range(8)])
        round_defs = [("Round of 32", 16, 18), ("Round of 16", 8, 23), ("Quarter-final", 4, 28), ("Semi-final", 2, 33), ("Third Place", 1, 37), ("Final", 1, 38)]
    elif spec["ko_matches"] == 16:
        round_defs = [("Round of 16", 8, 18), ("Quarter-final", 4, 23), ("Semi-final", 2, 28), ("Third Place", 1, 32), ("Final", 1, 33)]
    else:
        round_defs = [("Quarter-final", 4, 17), ("Semi-final", 2, 22), ("Third Place", 1, 26), ("Final", 1, 27)]

    active = advancers[:]
    losers_sf: list[str] = []
    for r_name, r_count, day_off in round_defs:
        next_round: list[str] = []
        if r_name == "Third Place":
            t1, t2 = losers_sf[0], losers_sf[1]
            idx = len(matches)
            matches.append({
                "match_id": f"P{match_num:03d}",
                "match_date": (start_day + timedelta(days=day_off)).isoformat(),
                "round": r_name,
                "group": "",
                "team1": t1,
                "team2": t2,
                "stage_priority": 1,
            })
            team_paths.setdefault(t1, []).append(idx)
            team_paths.setdefault(t2, []).append(idx)
            match_num += 1
            continue

        spread_days = 4 if r_count >= 8 else 2
        for k in range(r_count):
            t1, t2 = active[2 * k], active[2 * k + 1]
            idx = len(matches)
            prio = 3 if r_name == "Final" else (2 if r_name == "Semi-final" else 1)
            matches.append({
                "match_id": f"P{match_num:03d}",
                "match_date": (start_day + timedelta(days=day_off + (k % spread_days))).isoformat(),
                "round": r_name,
                "group": "",
                "team1": t1,
                "team2": t2,
                "stage_priority": prio,
            })
            team_paths.setdefault(t1, []).append(idx)
            team_paths.setdefault(t2, []).append(idx)
            next_round.append(t1)
            if r_name == "Semi-final":
                losers_sf.append(t2)
            match_num += 1
        active = next_round
    return matches, team_paths


def planner_calendar(matches, hours):
    # Synthetic dates use a fixed UTC kickoff so recovery has an unambiguous unit.
    kickoffs = [datetime.combine(date.fromisoformat(m["match_date"]), time(18), timezone.utc)
                for m in matches]
    return kickoffs, recovery_windows(kickoffs, hours)


def run_national_planner(
    state: CockpitState,
    country_code: str = "Germany",
    template_key: str = "32_64",
    k_venues: int = 10,
    balance_mode: str = "balanced",
) -> dict[str, Any]:
    """Model 2 (Mode B): Jointly select K stadiums inside CP-SAT with hub warm-start hints & KO capacity tiers."""
    from ortools.sat.python import cp_model

    if country_code not in _COUNTRY_SPECS:
        raise ValueError(f"Unsupported host territory: {country_code!r}")
    if template_key not in _FORMAT_TEMPLATES:
        raise ValueError(f"Unsupported tournament template: {template_key!r}")
    if balance_mode not in _VALID_BALANCE_MODES:
        raise ValueError(f"Unsupported balance mode: {balance_mode!r}")

    pools = _load_country_stadium_pools()
    pool = pools[country_code]
    matches, team_paths = _generate_template_fixtures(template_key)
    kickoffs, windows = planner_calendar(matches, state.inputs.costs.hours)
    min_k = max(map(len, windows))
    k_int = int(k_venues)
    if not min_k <= k_int <= len(pool):
        raise ValueError(f"This calendar needs at least {min_k} stadiums for "
                         f"{state.inputs.costs.hours} h between kickoffs. {country_code} has {len(pool)}.")

    max_cap = max(v["capacity"] for v in pool)
    scored_pool = []
    for v in pool:
        cap_score = 60.0 * (v["capacity"] / max_cap)
        air_score = 40.0 * max(0.0, 1.0 - min(v["airport_km"], 80.0) / 80.0)
        scored_pool.append({**v, "readiness_score": round(cap_score + air_score, 1)})
    scored_pool.sort(key=lambda r: (-r["readiness_score"], -r["capacity"]))

    m_count = len(matches)
    v_count = len(scored_pool)
    dist_mat = [
        [int(round(_haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]))) for b in scored_pool]
        for a in scored_pool
    ]
    gateway = max(pool, key=lambda v: v["capacity"])["airport_iata"]
    airport = _load_openflights_iata()[4]
    point = airport["SXF" if gateway == "BER" and "BER" not in airport else gateway]
    costs = TravelCosts(state.project_root, dist_mat, [(v["lat"], v["lon"]) for v in scored_pool],
                        team_paths, common_origin=(gateway, point[1:]))
    top_cap = sorted(range(v_count), key=lambda i: (-scored_pool[i]["capacity"], -scored_pool[i]["readiness_score"]))

    # Deterministic spatial + capacity greedy seed for fast high-quality warm-start hints
    seed_selected = top_cap[: min(2, k_int)]
    remaining = [i for i in range(v_count) if i not in seed_selected]
    while len(seed_selected) < k_int and remaining:
        if balance_mode == "compact":
            pick = min(remaining, key=lambda i: sum(dist_mat[i][s] for s in seed_selected) / len(seed_selected))
        else:
            pick = max(
                remaining,
                key=lambda i: scored_pool[i]["readiness_score"] * 0.5 - (sum(dist_mat[i][s] for s in seed_selected) / len(seed_selected)) * 0.025,
            )
        seed_selected.append(pick)
        remaining.remove(pick)

    hub_buckets: dict[str, list[int]] = {}
    for vi in seed_selected:
        hub_buckets.setdefault(scored_pool[vi]["cluster"], []).append(vi)
    hub_names = sorted(hub_buckets, key=lambda h: -len(hub_buckets[h]))

    model = cp_model.CpModel()
    used = [model.NewBoolVar(f"used_{v}") for v in range(v_count)]
    model.Add(sum(used) == k_int)
    for vi in range(v_count):
        model.AddHint(used[vi], 1 if vi in seed_selected else 0)

    final_eligible = top_cap[: max(1, min(2, v_count))]
    sf_eligible = top_cap[: max(2, min(4, v_count))]
    qf_eligible = top_cap[: max(4, min(v_count, max(4, k_int // 2 + 1)))]
    r16_eligible = top_cap[: max(4, min(v_count, math.ceil(k_int * 0.75)))]
    if balance_mode == "balanced":
        for anchor_idx in top_cap[: min(2, k_int)]:
            model.Add(used[anchor_idx] == 1)

    assign: dict[tuple[int, int], cp_model.IntVar] = {}
    venue_choice: list[cp_model.IntVar] = []
    min_load = max(1, (m_count // k_int) - 2)
    max_load = math.ceil(m_count / k_int) + (2 if balance_mode == "balanced" else 5)
    hint_day_used: set[tuple[str, int]] = set()
    hint_load: Counter[int] = Counter()
    grp_hub_map: dict[str, str] = {}

    for m_idx, match in enumerate(matches):
        rnd = match["round"]
        if rnd == "Final" or match["match_id"] == "P001":
            eligible = final_eligible
        elif rnd == "Semi-final":
            eligible = sf_eligible
        elif rnd in ("Quarter-final", "Third Place"):
            eligible = qf_eligible
        elif "Round of" in rnd:
            eligible = r16_eligible
        else:
            eligible = list(range(v_count))

        pref = [v for v in seed_selected if v in eligible] or eligible
        if match["group"]:
            if match["group"] not in grp_hub_map:
                grp_hub_map[match["group"]] = hub_names[(ord(match["group"][-1]) - 65) % len(hub_names)]
            h_target = grp_hub_map[match["group"]]
            same_hub = [v for v in pref if scored_pool[v]["cluster"] == h_target]
            pref = same_hub + [v for v in pref if v not in same_hub]
        avail = [v for v in pref if (match["match_date"], v) not in hint_day_used and hint_load[v] < max_load]
        if not avail:
            avail = [v for v in pref if (match["match_date"], v) not in hint_day_used] or pref
        hint_v = min(avail, key=lambda v: hint_load[v])
        hint_day_used.add((match["match_date"], hint_v))
        hint_load[hint_v] += 1

        for v_idx in eligible:
            var = model.NewBoolVar(f"pm{m_idx}_v{v_idx}")
            assign[m_idx, v_idx] = var
            model.Add(var <= used[v_idx])
            model.AddHint(var, 1 if v_idx == hint_v else 0)
        model.Add(sum(assign[m_idx, v_idx] for v_idx in eligible) == 1)
        vc = model.NewIntVar(0, v_count - 1, f"p_vc_{m_idx}")
        model.Add(vc == sum(v_idx * assign[m_idx, v_idx] for v_idx in eligible))
        venue_choice.append(vc)

    constrain_bookings(model, assign, windows, v_count)

    for v_idx in range(v_count):
        v_vars = [assign[i, v_idx] for i in range(m_count) if (i, v_idx) in assign]
        model.Add(sum(v_vars) >= min_load * used[v_idx])
        model.Add(sum(v_vars) <= max_load * used[v_idx])

    # First solve exactly these constraints without a travel objective to obtain a
    # downloadable feasible reference. Then minimize carbon under the same rules.
    def assignments(solver):
        return [solver.Value(choice) for choice in venue_choice]

    with _SOLVER_SEMAPHORE:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 8
        solver.parameters.num_search_workers = 8
        status = solver.Solve(model)
        if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            raise RuntimeError(f"No feasible reference found ({solver.StatusName(status)})")
        reference_choices = assignments(solver)
        reference_carbon = costs.ledger(team_paths, reference_choices)
        model.ClearHints()
        for (m, v), flag in assign.items():
            model.AddHint(flag, int(reference_choices[m] == v))
        carbon = costs.objective(model, team_paths, venue_choice)
        model.Add(carbon <= reference_carbon["total_kg"])
        model.Minimize(carbon)
        status = solver.Solve(model)
        if status in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            choices = assignments(solver)
            status_name = solver.StatusName(status)
            bound_kg = round(solver.BestObjectiveBound())
        elif status == cp_model.UNKNOWN:
            choices = reference_choices
            status_name = "FEASIBLE_REFERENCE"
            bound_kg = None
        else:
            raise RuntimeError(f"Carbon solve disagrees with feasible reference ({solver.StatusName(status)})")

    planned_rows: list[dict[str, Any]] = []
    match_counts = [0] * v_count
    ko_counts = [0] * v_count
    for m_idx, match in enumerate(matches):
        v_idx = choices[m_idx]
        st = scored_pool[v_idx]
        match_counts[v_idx] += 1
        if match["round"] != "Group Stage":
            ko_counts[v_idx] += 1
        planned_rows.append({
            "match_id": match["match_id"],
            "match_date": match["match_date"],
            "kickoff_utc": kickoffs[m_idx].isoformat(),
            "round": match["round"],
            "group": match["group"],
            "team1": match["team1"],
            "team2": match["team2"],
            "stadium_id": st["stadium_id"],
            "stadium_name": st["stadium_name"],
            "host_city": st["host_city"],
            "hub": st["cluster"],
            "capacity": st["capacity"],
        })

    plan_carbon = costs.ledger(team_paths, choices)
    opt_km = sum(dist_mat[choices[a]][choices[b]] for path in team_paths.values()
                 for a, b in zip(path, path[1:]))
    selected_indices = set(choices)
    selected = [scored_pool[i] for i in sorted(selected_indices)]
    roadmap = [
        {
            **scored_pool[i],
            "selected": i in selected_indices,
            "matches_assigned": match_counts[i],
            "ko_matches_assigned": ko_counts[i],
        }
        for i in range(v_count)
    ]

    sample_teams = list(team_paths.keys())[:4]
    sample_paths = []
    for t in sample_teams:
        pts = [scored_pool[choices[m_i]] for m_i in team_paths[t]]
        sample_paths.append({
            "team": t,
            "lats": [p["lat"] for p in pts],
            "lons": [p["lon"] for p in pts],
            "cities": [p["host_city"] for p in pts],
        })

    spec = _COUNTRY_SPECS[country_code]
    tmpl = _FORMAT_TEMPLATES[template_key]
    csv_text = pd.DataFrame(planned_rows).to_csv(index=False)

    return {
        "country_code": country_code,
        "country_label": spec["label"],
        "geo_scope": spec["geo_scope"],
        "evidence": spec["evidence"],
        "pool_scope": spec["pool_scope"],
        "grid_gco2_kwh": _country_grid_gco2(country_code, pool),
        "rail_share_pct": spec["rail_share_pct"],
        "template_key": template_key,
        "template_label": tmpl["label"],
        "min_k_allowed": min_k,
        "k_selected": len(selected),
        "k_available": len(pool),
        "recommended_k": tmpl["recommended_k"],
        "solver_status": status_name,
        "optimized_team_km": opt_km,
        "carbon": plan_carbon,
        "scenario": costs.assumptions,
        "best_bound_kg": bound_kg,
        "reference_carbon": reference_carbon,
        "reference_csv": pd.DataFrame([
            {"match_id": m["match_id"], "kickoff_utc": kickoffs[i].isoformat(),
             "team1": m["team1"], "team2": m["team2"],
             "stadium_id": scored_pool[v]["stadium_id"], "host_city": scored_pool[v]["host_city"]}
            for i, (m, v) in enumerate(zip(matches, reference_choices))
        ]).to_csv(index=False),
        "team_co2e_tonnes": plan_carbon["team_kg"] / 1000,
        "avg_capacity": int(round(sum(s["capacity"] for s in selected) / len(selected))),
        "avg_airport_km": round(sum(s["airport_km"] for s in selected) / len(selected), 1),
        "roadmap": roadmap,
        "sample_paths": sample_paths,
        "schedule_rows": planned_rows,
        "csv_text": csv_text,
        "available_countries": [{"code": k, "label": v["label"], "count": len(pools[k])} for k, v in _COUNTRY_SPECS.items()],
        "available_templates": [{"key": k, "label": v["label"]} for k, v in _FORMAT_TEMPLATES.items()],
    }


def compute_global_bids(
    template_key: str = "48_104",
    w_travel: float = 40.0,
    w_venue: float = 35.0,
    w_grid: float = 25.0,
) -> dict[str, Any]:
    """Model 3 (Mode C): Multi-country feasibility screen, Pareto frontier, and sensitivity."""
    if template_key not in _FORMAT_TEMPLATES:
        raise ValueError(f"Unsupported tournament template: {template_key!r}")
    for w_name, w_val in (("w_travel", w_travel), ("w_venue", w_venue), ("w_grid", w_grid)):
        if not math.isfinite(w_val) or w_val < 0.0 or w_val > 1000.0:
            raise ValueError(f"Invalid weight {w_name}={w_val!r}; must be a finite number between 0 and 1000.")

    pools = _load_country_stadium_pools()
    tmpl = _FORMAT_TEMPLATES[template_key]
    req_venues = int(tmpl["recommended_k"])

    sum_w = w_travel + w_venue + w_grid
    if sum_w <= 0.0:
        wt = wv = wg = 1.0 / 3.0
    else:
        wt, wv, wg = w_travel / sum_w, w_venue / sum_w, w_grid / sum_w

    rows = []
    for code, spec in _COUNTRY_SPECS.items():
        pool = pools[code]
        pair_dists = [
            _haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
            for a, b in combinations(pool, 2)
        ]
        hub_dists = [
            _haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
            for a, b in combinations(pool, 2)
            if a["cluster"] == b["cluster"]
        ]
        mean_inter_km = round(float(np.mean(pair_dists)) if pair_dists else 0.0, 1)
        hub_mean_km = round(float(np.mean(hub_dists)) if hub_dists else mean_inter_km, 1)
        # Regional clustering governs 70% of matches (groups/early KO); continental span governs ~30%
        effective_km = round(0.7 * hub_mean_km + 0.3 * mean_inter_km, 1)
        avg_airport_km = round(float(np.mean([s["airport_km"] for s in pool])), 1)
        avg_cap = int(round(np.mean([s["capacity"] for s in pool])))
        n_40k = sum(1 for s in pool if s["capacity"] >= 40_000)
        n_60k = sum(1 for s in pool if s["capacity"] >= 60_000)
        n_80k = sum(1 for s in pool if s["capacity"] >= 80_000)
        total_seats = sum(s["capacity"] for s in pool)

        venue_ratio = min(1.0, len(pool) / req_venues)
        cap_quality = min(1.0, (n_40k / max(1, req_venues)) * 0.7 + (1.0 if n_60k >= 2 else n_60k * 0.5) * 0.3)
        readiness_raw = round(100.0 * (0.65 * venue_ratio + 0.35 * cap_quality), 1)
        eligible = len(pool) >= req_venues and n_40k >= min(len(pool), req_venues - 2)
        gate_status = "PASS" if eligible else f"NEEDS +{max(0, req_venues - len(pool))} VENUES"
        grid_val = _country_grid_gco2(code, pool)
        rows.append({
            "country_code": code,
            "country_label": spec["short_label"],
            "pool_scope": spec["pool_scope"],
            "venues_verified": len(pool),
            "required_venues": req_venues,
            "mean_inter_venue_km": effective_km,
            "all_pairs_km": mean_inter_km,
            "hub_mean_km": hub_mean_km,
            "avg_airport_km": avg_airport_km,
            "avg_capacity": avg_cap,
            "total_seats": total_seats,
            "n_40k": n_40k,
            "n_60k": n_60k,
            "n_80k": n_80k,
            "grid_gco2_kwh": grid_val,
            "rail_share_pct": spec["rail_share_pct"],
            "readiness_score": readiness_raw,
            "eligible": eligible,
            "gate_status": gate_status,
            "evidence": spec["evidence"],
        })

    # Normalize metrics across candidates on realistic physical bounds
    max_dist = max(2200.0, max(r["mean_inter_venue_km"] for r in rows))
    max_grid = max(750.0, max(r["grid_gco2_kwh"] for r in rows))
    max_air = max(35.0, max(r["avg_airport_km"] for r in rows))

    for r in rows:
        travel_sub = 100.0 * max(0.0, 1.0 - r["mean_inter_venue_km"] / (max_dist * 1.05))
        grid_sub = 100.0 * (0.6 * max(0.0, 1.0 - r["grid_gco2_kwh"] / (max_grid * 1.05)) + 0.4 * (r["rail_share_pct"] / 60.0))
        air_bonus = 100.0 * max(0.0, 1.0 - r["avg_airport_km"] / (max_air * 1.15))
        venue_sub = 0.75 * r["readiness_score"] + 0.25 * air_bonus
        composite = wt * travel_sub + wv * venue_sub + wg * grid_sub
        r["travel_compactness_score"] = round(travel_sub, 1)
        r["grid_transit_score"] = round(min(100.0, grid_sub), 1)
        r["weighted_score"] = round(composite, 1)

    # Identify strict non-dominated Pareto set on (min mean_inter_venue_km, max readiness_score)
    for r in rows:
        dominated = any(
            other["country_code"] != r["country_code"]
            and other["mean_inter_venue_km"] <= r["mean_inter_venue_km"]
            and other["readiness_score"] >= r["readiness_score"]
            and (
                other["mean_inter_venue_km"] < r["mean_inter_venue_km"]
                or other["readiness_score"] > r["readiness_score"]
            )
            for other in rows
        )
        r["pareto_optimal"] = not dominated

    # Lexicographic sort: eligible (PASS) hosts ALWAYS rank strictly above disqualified pools
    rows.sort(key=lambda r: (0 if r["eligible"] else 1, -r["weighted_score"], r["mean_inter_venue_km"]))
    return {
        "template_key": template_key,
        "template_label": tmpl["label"],
        "weights": {"travel": round(wt * 100, 1), "venue": round(wv * 100, 1), "grid": round(wg * 100, 1)},
        "candidates": rows,
        "available_templates": [{"key": k, "label": v["label"]} for k, v in _FORMAT_TEMPLATES.items()],
    }


def build_template_csv(state: CockpitState, include_official: bool = False) -> str:
    """Return 104-match blank CSV template or official openfootball grounds CSV."""
    inputs = state.inputs
    out = inputs.schedule[["match_id", "match_date", "match_time", "round", "group", "team1", "team2"]].copy()
    if include_official:
        official = load_official_openfootball_assignment(inputs)
        venues_idx = inputs.venues.set_index("stadium_id")
        out["venue_id"] = [official[i] for i in range(len(out))]
        out["host_city"] = out["venue_id"].map(venues_idx["host_city"])
    else:
        out["venue_id"] = ""
        out["host_city"] = ""
    return out.to_csv(index=False)


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj


def make_handler(state: CockpitState) -> type[BaseHTTPRequestHandler]:
    """Create HTTP handler bound to shared CockpitState."""

    class CockpitHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return

        def _send_security_headers(self, cache_store: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            if not cache_store:
                self.send_header("Cache-Control", "no-store")

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(_json_safe(payload), allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._send_security_headers(cache_store=False)
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, data: bytes, content_type: str, filename: str | None = None) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self._send_security_headers(cache_store=True)
            if filename:
                safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
                self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 5 * 1024 * 1024:
                raise ValueError("Request body empty or exceeds 5 MB limit")
            parsed = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON payload must be an object")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            try:
                if path == "/" or path == "/index.html":
                    self._send_bytes(STATIC_INDEX.read_bytes(), "text/html; charset=utf-8")
                elif path == "/health":
                    inputs = state.inputs
                    self._send_json({
                        "status": "ONLINE",
                        "engine": "FIFA-3-Model-Carbon-Planner",
                        "matches": len(inputs.schedule),
                        "venues": len(inputs.venues),
                    })
                elif path == "/api/optimizer":
                    self._send_json(build_optimizer_payload(state, original_only=qs.get("view") == ["original"]))
                elif path == "/api/spectator-mc":
                    fans = int(qs.get("fans", ["6810966"])[0])
                    n_iter = int(qs.get("n", ["10000"])[0])
                    self._send_json(compute_spectator_mc(fans, n_iter, float(qs.get("matches_per_visitor", ["2"])[0])))
                elif path == "/api/planner-options":
                    hours = state.inputs.costs.hours
                    self._send_json({
                        "pool_sizes": {code: len(pool) for code, pool in _load_country_stadium_pools().items()},
                        "min_k": {key: max(map(len, planner_calendar(_generate_template_fixtures(key)[0], hours)[1]))
                                  for key in _FORMAT_TEMPLATES},
                    })
                elif path == "/api/planner":
                    self._send_json(
                        {"detail": "Use POST /api/planner to run the tournament planner."},
                        status=HTTPStatus.METHOD_NOT_ALLOWED,
                    )
                elif path == "/api/bids":
                    tmpl = qs.get("template", ["48_104"])[0]
                    wt = float(qs.get("w_travel", ["40"])[0])
                    wv = float(qs.get("w_venue", ["35"])[0])
                    wg = float(qs.get("w_grid", ["25"])[0])
                    self._send_json(compute_global_bids(tmpl, wt, wv, wg))
                elif path == "/api/download":
                    kind = qs.get("kind", ["template"])[0]
                    with state._lock:
                        inputs = state.inputs
                        best = state.ref_run if kind == "reference" else state.best_run
                    if kind in {"optimized", "reference"}:
                        if best is None:
                            self._send_json({"detail": "Run optimizer first to download optimized schedule."}, status=HTTPStatus.NOT_FOUND)
                            return
                        out = build_schedule_output(inputs, best.assignment)
                        self._send_bytes(out.to_csv(index=False).encode("utf-8"), "text/csv; charset=utf-8", f"fifa_2026_{kind}_schedule.csv")
                    elif kind == "official":
                        self._send_bytes(build_template_csv(state, include_official=True).encode("utf-8"), "text/csv; charset=utf-8", "fifa_2026_official_openfootball_schedule.csv")
                    else:
                        self._send_bytes(build_template_csv(state, include_official=False).encode("utf-8"), "text/csv; charset=utf-8", "fifa_2026_schedule_assignment_template.csv")
                else:
                    self._send_json({"detail": f"Not found: {path}"}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"detail": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body() if self.headers.get("Content-Length") else {}
                if path == "/api/optimize":
                    sec = body.get("time_limit_seconds", 20)
                    if type(sec) is not int or sec not in INTERACTIVE_SEARCH_SECONDS:
                        raise ValueError("Choose a search budget of 10, 20, or 40 seconds")
                    with _SOLVER_SEMAPHORE:
                        with state._lock:
                            inputs = state.inputs
                            incumbent, reference = state.best_run, state.ref_run
                        res: OptimizationResult = optimize_2026_schedule(
                            inputs, time_limit_seconds=sec, interactive=True, incumbent=incumbent, reference=reference
                        )
                    with state._lock:
                        if res.best_found.preferred_to(state.best_run):
                            state.best_run = res.best_found
                        if res.high_travel_reference and res.high_travel_reference.preferred_to(state.ref_run, maximize=True):
                            state.ref_run = res.high_travel_reference
                        state.reference_error = res.reference_error
                    payload = build_optimizer_payload(state)
                    payload["search_savings_kg"] = res.search_savings_kg
                    self._send_json(payload)
                elif path == "/api/audit-official":
                    official_assign = load_official_openfootball_assignment(state.inputs)
                    self._send_json(build_optimizer_payload(state, True, submitted_assignment=official_assign,
                                                            submitted_label="Reconstructed 2026 tournament grounds"))
                elif path == "/api/audit-upload":
                    csv_text = str(body.get("csv_text", ""))
                    raw_name = Path(str(body.get("filename", "uploaded_schedule.csv"))).name
                    safe_label = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name)[:100] or "uploaded_schedule.csv"
                    if not csv_text.strip() or len(csv_text) > 2 * 1024 * 1024:
                        raise ValueError("CSV upload is empty or exceeds 2 MB limit")
                    frame = pd.read_csv(io.StringIO(csv_text))
                    parsed_assign = parse_submitted_assignment(state.inputs, frame)
                    self._send_json(build_optimizer_payload(state, bool(body.get("find_swaps", True)),
                                                            submitted_assignment=parsed_assign, submitted_label=safe_label))
                elif path == "/api/planner":
                    country = str(body.get("country", "Germany"))
                    tmpl = str(body.get("template", "32_64"))
                    k_val = int(body.get("k", 10))
                    bal = str(body.get("balance", "balanced"))
                    self._send_json(run_national_planner(state, country, tmpl, k_val, bal))
                else:
                    self._send_json({"detail": f"Not found: {path}"}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"detail": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    return CockpitHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FIFA Carbon Optimizer & Bid Planner UI server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()

    state = CockpitState(PROJECT_ROOT)
    _ = state.inputs
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    print(f"FIFA 3-Model Carbon & Bid Console running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
