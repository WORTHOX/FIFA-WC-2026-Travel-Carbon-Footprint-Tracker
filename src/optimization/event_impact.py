"""2026 event footprint holding the audience and other event activities fixed across schedules."""
from src.models.spectator_model import (
    AVG_DOMESTIC_AIR_KM, AVG_GROUND_KM, AVG_INTL_DISTANCE_KM, DOMESTIC_AIR_FACTOR,
    DOMESTIC_AIR_FAN_PCT, DOMESTIC_GROUND_FAN_PCT, GROUND_FACTOR, INTERNATIONAL_FAN_PCT,
    INTL_AIR_FACTOR, ROUND_TRIP_MULTIPLIER,
)

OFFICIAL_MATCH_VISITS = 6_810_966
GROUND_KG_PER_PASSENGER_KM = GROUND_FACTOR / 1.6
# Greenly, "FIFA World Cup 2026: What's the Real Carbon Footprint?", 2026 results table.
# Replace both travel categories. Retain all remaining categories once, including intra-city transport.
OTHER_EVENT_KG = (7_767_543 - 17_677 - 6_817_762) * 1000


def spectator_round_trips(visitors):
    segments = []
    remaining = visitors
    modes = [
        ("International Air", INTERNATIONAL_FAN_PCT, AVG_INTL_DISTANCE_KM, INTL_AIR_FACTOR),
        ("Domestic Air", DOMESTIC_AIR_FAN_PCT, AVG_DOMESTIC_AIR_KM, DOMESTIC_AIR_FACTOR),
        ("Ground (car proxy)", DOMESTIC_GROUND_FAN_PCT, AVG_GROUND_KM, GROUND_KG_PER_PASSENGER_KM),
    ]
    for i, (mode, share, km, factor) in enumerate(modes):
        count = int(visitors * share) if i < len(modes) - 1 else remaining
        remaining -= count
        kg = round(count * km * factor * ROUND_TRIP_MULTIPLIER)
        segments.append(dict(segment=mode, spectator_count=count, fan_pct=round(share * 100, 1),
                             avg_distance_km=km, factor_kg_per_km=factor, total_kg=kg,
                             total_co2e_mt=round(kg / 1e9, 4)))
    total = sum(row["total_kg"] for row in segments)
    for row in segments:
        row["co2_share_pct"] = round(100 * row["total_kg"] / total, 1) if total else 0.0
    return total, segments


def event_impact(original_team_kg, compared_team_kg, match_visits=OFFICIAL_MATCH_VISITS):
    """Conditional event comparison under the dashboard's two-matches-per-visitor assumption."""
    visitors = round(match_visits / 2)
    spectator_kg, _ = spectator_round_trips(visitors)
    original = original_team_kg + spectator_kg + OTHER_EVENT_KG
    saved = original_team_kg - compared_team_kg
    return {
        "original_team_kg": original_team_kg, "compared_team_kg": compared_team_kg,
        "spectator_kg": spectator_kg, "other_event_kg": OTHER_EVENT_KG,
        "original_event_kg": original, "compared_event_kg": original - saved,
        "saved_kg": saved, "event_reduction_pct": 100 * saved / original,
        "team_reduction_pct": 100 * saved / original_team_kg if original_team_kg else None,
        "offset_kg_per_visitor": saved / visitors,
    }
