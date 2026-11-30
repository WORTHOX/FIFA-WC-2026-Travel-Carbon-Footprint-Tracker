"""Elapsed-time booking policy and schedule-dependent team and supporter accounting."""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pandas as pd


def recovery_windows(kickoffs, hours):
    """Maximal sets of matches that need distinct pitches. Exactly 'hours' is legal."""
    if not isinstance(hours, int) or hours <= 0:
        raise ValueError("Pitch interval must be a positive integer in hours")
    ordered = sorted(range(len(kickoffs)), key=kickoffs.__getitem__)
    end = previous_end = 0
    windows = []
    for start, match in enumerate(ordered):
        boundary = kickoffs[match] + timedelta(hours=hours)
        while end < len(ordered) and kickoffs[ordered[end]] < boundary:
            end += 1
        if end > previous_end:
            windows.append(tuple(ordered[start:end]))
            previous_end = end
    return windows


def constrain_bookings(model, assignments, windows, venue_count):
    for window in windows:
        for venue in range(venue_count):
            choices = [assignments[m, venue] for m in window if (m, venue) in assignments]
            if len(choices) > 1:
                model.AddAtMostOne(choices)


def haversine_km(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


@dataclass(frozen=True)
class Leg:
    mode: str
    team_kg: int
    supporter_kg: int

    @property
    def kg(self):
        return self.team_kg + self.supporter_kg


class TravelCosts:
    """Each team's cohort enters once, follows that team's fixtures and returns once."""

    def __init__(self, root: Path, distances, coordinates, teams, *, common_origin=None, team_only=False):
        spec = json.loads((root / "data/reference/travel_scenario.json").read_text())
        self.hours = spec["pitch_interval_hours"]
        followers = 0 if team_only else spec["supporters_per_team"]
        for setting in ("road_limit_km", "road_distance_multiplier", "car_occupancy"):
            if not math.isfinite(spec[setting]) or spec[setting] <= 0:
                raise ValueError(f"{setting} must be finite and positive")
        if type(followers) is not int or followers < 0:
            raise ValueError("supporters_per_team must be a non-negative integer")
        factors = pd.read_csv(root / "data/reference/dim_emission_factors.csv").set_index("haul_class")
        rates = factors["defra_factor_kg_per_km"].to_dict()

        def leg(km):
            if km < spec["road_limit_km"]:
                routed = km * spec["road_distance_multiplier"]
                return Leg("road", round(routed * rates["Ground_Bus"]),
                           round(routed * followers * rates["Personal_Car"] / spec["car_occupancy"]))
            band = "Short" if km < 1500 else "Medium" if km < 3500 else "Long"
            return Leg("air", round(km * rates[f"{band}_Haul_Air"]),
                       round(km * followers * rates[f"{band}_Haul_Economy"]))

        self.between = [[leg(km) for km in row] for row in distances]
        if common_origin is None:
            airports = pd.read_csv(root / "Collection/FIFA_Raw_Package/03_Airports/openflights_airports.dat",
                                   header=None, usecols=[4, 6, 7]).drop_duplicates(4).set_index(4)
            origins = {t: spec["team_origin_airports"][t] for t in teams}
            points = {t: tuple(airports.loc[code, [6, 7]]) for t, code in origins.items()}
            origin_basis = "One illustrative home airport per team"
        else:
            code, point = common_origin
            origins = dict.fromkeys(teams, code)
            points = dict.fromkeys(teams, point)
            origin_basis = f"All template teams start and finish at host gateway {code}"
        self.origin = {t: [leg(haversine_km(point, venue)) for venue in coordinates]
                       for t, point in points.items()}
        self.assumptions = {
            "scenario": "Team travel" if team_only else spec["scenario"], "supporters_per_team": followers,
            "unique_supporters": followers * len(teams), "origin_basis": origin_basis,
            "origin_airports": origins, "pitch_interval_hours": self.hours,
            "road_limit_km": spec["road_limit_km"], "car_occupancy": spec["car_occupancy"],
            "road_distance_multiplier": spec["road_distance_multiplier"],
            "factor_source": "data/reference/dim_emission_factors.csv (project DEFRA 2025 proxies)",
        }

    def itinerary(self, team, path, choices):
        yield "access", self.origin[team][choices[path[0]]]
        for a, b in zip(path, path[1:]):
            yield "intermatch", self.between[choices[a]][choices[b]]
        yield "access", self.origin[team][choices[path[-1]]]

    def ledger(self, paths, choices):
        totals = Counter({"road_kg": 0, "air_kg": 0})
        for team, path in paths.items():
            for phase, leg in self.itinerary(team, path, choices):
                totals["team_kg"] += leg.team_kg
                totals["supporter_kg"] += leg.supporter_kg
                totals[f"supporter_{phase}_kg"] += leg.supporter_kg
                totals[f"{leg.mode}_kg"] += leg.kg
        totals["total_kg"] = totals["team_kg"] + totals["supporter_kg"]
        return dict(totals)

    def objective(self, model, paths, venue_choices):
        """Use the same rounded kg per leg as the reported ledger."""
        flat = [leg.kg for row in self.between for leg in row]
        n = len(self.between)
        terms = []
        for team, path in paths.items():
            access = [leg.kg for leg in self.origin[team]]
            for m in (path[0], path[-1]):
                cost = model.NewIntVar(min(access), max(access), "")
                model.AddElement(venue_choices[m], access, cost)
                terms.append(cost)
            for a, b in zip(path, path[1:]):
                pair = model.NewIntVar(0, n * n - 1, "")
                model.Add(pair == n * venue_choices[a] + venue_choices[b])
                cost = model.NewIntVar(0, max(flat), "")
                model.AddElement(pair, flat, cost)
                terms.append(cost)
        return sum(terms)
