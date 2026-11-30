"""Checks linking the shared schedule rules, emissions objective, and both exports."""
import unittest
from datetime import datetime, timedelta, timezone

from src.optimization.schedule_auditor import (
    evaluate_assignment, load_2026_inputs, load_official_openfootball_assignment, recommend_single_swaps,
)
from src.optimization.travel import Leg, TravelCosts, recovery_windows
from src.optimization.event_impact import event_impact, spectator_round_trips


class TravelScenarioTest(unittest.TestCase):
    def test_event_comparison_counts_each_component_once_and_preserves_increases(self):
        visitors = 3_405_483
        fan_kg, modes = spectator_round_trips(visitors)
        self.assertEqual(sum(mode["spectator_count"] for mode in modes), visitors)
        self.assertEqual(sum(mode["total_kg"] for mode in modes), fan_kg)
        impact = event_impact(32_573_680, 33_573_680)
        self.assertEqual(impact["original_event_kg"], 32_573_680 + fan_kg + 932_104_000)
        self.assertEqual(impact["compared_event_kg"], impact["original_event_kg"] + 1_000_000)
        self.assertLess(impact["event_reduction_pct"], 0)
        self.assertEqual(impact["offset_kg_per_visitor"], -1_000_000 / visitors)

    def test_exact_pitch_interval_is_allowed(self):
        start = datetime(2026, 6, 1, 22, tzinfo=timezone.utc)
        times = [start, start + timedelta(hours=48), start + timedelta(hours=47, minutes=59)]
        self.assertEqual(recovery_windows(times, 48), [(0, 2), (2, 1)])
        self.assertEqual(recovery_windows(times, 72), [(0, 2, 1)])

    def test_one_arrival_and_return_per_following_cohort(self):
        from pathlib import Path
        costs = TravelCosts(Path(__file__).resolve().parents[1], [[0, 100], [100, 0]],
                            [(0, 0), (0, 1)], ["A"], common_origin=("Test origin", (0, 0)))
        # The fixture changes venue, then returns to the first city. No home flights between games.
        costs.origin["A"] = [Leg("air", 10, 50), Leg("air", 20, 100)]
        ledger = costs.ledger({"A": (0, 1, 2)}, [0, 1, 0])
        self.assertEqual(ledger["team_kg"], 20 + 2 * round(120 * 1.12))
        self.assertEqual(ledger["supporter_access_kg"], 100)
        self.assertEqual(ledger["supporter_intermatch_kg"], 2 * round(120 * 1000 * 0.171 / 1.6))
        self.assertEqual(ledger["total_kg"], ledger["team_kg"] + ledger["supporter_kg"])
        self.assertEqual(ledger["total_kg"], ledger["air_kg"] + ledger["road_kg"])

    def test_suggested_swaps_pass_full_audit_and_reconcile_to_kg(self):
        inputs = load_2026_inputs()
        official = load_official_openfootball_assignment(inputs)
        audit = evaluate_assignment(inputs, official)
        idx = dict(zip(inputs.schedule.match_id, inputs.schedule.index))
        swaps = recommend_single_swaps(inputs, official)
        self.assertFalse(swaps.empty)
        for swap in swaps.itertuples():
            changed = dict(official)
            a, b = idx[swap.match_a], idx[swap.match_b]
            changed[a], changed[b] = changed[b], changed[a]
            after = evaluate_assignment(inputs, changed)
            self.assertTrue(after["feasible"], after["violations"])
            self.assertEqual(audit["carbon"]["total_kg"] - after["carbon"]["total_kg"], swap.carbon_kg_saved)
