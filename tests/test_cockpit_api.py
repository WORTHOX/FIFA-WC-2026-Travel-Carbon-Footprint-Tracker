"""Integration tests for the WC26 Telemetry Cockpit HTTP API and UI."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from app.server import PROJECT_ROOT, CockpitState, make_handler
from src.optimization.schedule_auditor import SolverRun, check_cp_sat_runtime, evaluate_assignment, optimize_2026_schedule


class TestCockpitServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.state = CockpitState(PROJECT_ROOT)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.state))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get_json(self, path: str) -> dict:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
            return json.loads(resp.read().decode("utf-8"))

    def _post_json(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            return json.loads(resp.read().decode("utf-8"))

    def test_html_and_health(self) -> None:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
            self.assertIn("side-nav", html)
            self.assertIn("Audit 2026 Schedule", html)
            self.assertIn("Plan a Host Country", html)
            self.assertIn("Compare Country Bids", html)
            self.assertIn("font-size: 16px", html)
            self.assertIn("FIFA Carbon", html)
            self.assertIn("--bg-ground:       #000000", html)
        health = self._get_json("/health")
        self.assertEqual(health["matches"], 104)
        self.assertEqual(health["venues"], 16)

    def test_data_endpoints_and_security_guards(self) -> None:
        opt = self._get_json("/api/optimizer")
        self.assertEqual(opt["official_2026_km"], 196958)

        mc = self._get_json("/api/spectator-mc?fans=6810966&n=1000")
        self.assertEqual(len(mc["segments"]), 3)
        self.assertEqual(mc["unique_visitors"], 3_405_483)
        self.assertGreater(mc["summary"]["mean_mt"], 0)

        bids = self._get_json("/api/bids?template=48_104&w_travel=40&w_venue=35&w_grid=25")
        self.assertEqual(len(bids["candidates"]), 7)
        # Lexicographic gating: eligible 16-venue host must rank #1 ahead of insufficient pools
        self.assertEqual(bids["candidates"][0]["country_code"], "USA_CAN_MEX")
        self.assertTrue(bids["candidates"][0]["eligible"])
        self.assertTrue(any(c.get("pareto_optimal") for c in bids["candidates"]))

        # Strix: GET /api/planner must be rejected (405) and NaN/negative weights rejected (400)
        with self.assertRaises(urllib.error.HTTPError) as ctx_get:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/planner?country=Germany")
        self.assertEqual(ctx_get.exception.code, 405)

        for bad_qs in ("w_travel=nan", "w_travel=-10", "template=99_999"):
            with self.assertRaises(urllib.error.HTTPError) as ctx_bid:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/bids?{bad_qs}")
            self.assertEqual(ctx_bid.exception.code, 400)

    def test_national_planner_and_validation(self) -> None:
        ok, err = check_cp_sat_runtime()
        if not ok:
            self.skipTest(f"OR-Tools runtime unavailable here: {err}")

        # Reject unsupported territory & under-capacitated K < peak_daily cleanly (400)
        for bad_body in (
            {"country": "Atlantis", "template": "32_64", "k": 8, "balance": "balanced"},
            {"country": "Qatar", "template": "48_104", "k": 4, "balance": "balanced"},
        ):
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/planner",
                data=json.dumps(bad_body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 400)

        plan = self._post_json(
            "/api/planner",
            {"country": "Germany", "template": "32_64", "k": 10, "balance": "balanced"},
        )
        self.assertEqual(plan["k_selected"], 10)
        self.assertLessEqual(plan["carbon"]["total_kg"], plan["reference_carbon"]["total_kg"])
        for payload in [plan["csv_text"], plan["reference_csv"]]:
            bookings = {}
            for row in csv.DictReader(io.StringIO(payload)):
                bookings.setdefault(row["stadium_id"], []).append(datetime.fromisoformat(row["kickoff_utc"]))
            for times in bookings.values():
                times.sort()
                for first, second in zip(times, times[1:]):
                    self.assertGreaterEqual((second - first).total_seconds() / 3600, 48)
        self.assertEqual(len(plan["roadmap"]), 12)
        self.assertEqual(len(plan["schedule_rows"]), 64)
        self.assertIn(plan["solver_status"], ("FEASIBLE", "OPTIMAL", "FEASIBLE_REFERENCE"))
        selected_cities = {r["host_city"] for r in plan["roadmap"] if r["selected"]}
        self.assertIn("Berlin", selected_cities)
        self.assertIn("Munich", selected_cities)
        iatas = {r["airport_iata"] for r in plan["roadmap"]}
        self.assertTrue(iatas.isdisjoint({"TXL", "XFW", "RMS", "ESS"}))
        self.assertIn("match_id", plan["csv_text"].splitlines()[0].lower())

    def test_official_audit_and_csv_upload(self) -> None:
        official = self._post_json("/api/audit-official", {})
        self.assertEqual(official["submitted"]["distance_km"], 196958)
        self.assertTrue(official["submitted"]["feasible"])
        self.assertEqual(official["submitted"]["violations"], [])
        self.assertGreater(len(official["swaps"]), 0)
        self.assertEqual(official["event_impact"]["6810966"]["saved_kg"], 0)

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/download?kind=optimized") as resp:
            csv_text = resp.read().decode("utf-8")
        uploaded = self._post_json(
            "/api/audit-upload",
            {"filename": "../../opt.csv", "csv_text": csv_text, "find_swaps": False},
        )
        self.assertTrue(uploaded["submitted"]["feasible"])
        self.assertEqual(uploaded["submitted"]["label"], "opt.csv")
        self.assertEqual(uploaded["event_impact"]["6810966"]["compared_team_kg"], uploaded["submitted"]["carbon"]["team_kg"])

    def test_invalid_search_budgets(self) -> None:
        for seconds in (5, 30, 60, 10.5, None, "20", True):
            with self.subTest(seconds=seconds), self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post_json("/api/optimize", {"time_limit_seconds": seconds})
            with ctx.exception as response:
                self.assertEqual(response.code, 400)
                self.assertIn("10, 20, or 40", json.load(response)["detail"])

    def test_equal_cost_retains_strongest_bound(self) -> None:
        feasible = SolverRun({}, 0, "FEASIBLE", 100, 90, 10)
        optimal = SolverRun({}, 0, "OPTIMAL", 100, 100, 20)
        fallback = SolverRun({}, 0, "FEASIBLE_INCUMBENT", 100, None, 40)
        self.assertFalse(fallback.preferred_to(feasible))
        self.assertTrue(optimal.preferred_to(feasible))
        self.assertFalse(feasible.preferred_to(optimal))

    def test_cold_short_search_improves_original(self) -> None:
        ok, err = check_cp_sat_runtime()
        if not ok:
            self.skipTest(f"OR-Tools runtime unavailable here: {err}")
        inputs = self.state.inputs
        result = optimize_2026_schedule(inputs, 10, interactive=True)
        self.assertGreater(result.search_savings_kg, 0)
        for run in (result.best_found, result.high_travel_reference):
            audit = evaluate_assignment(inputs, run.assignment)
            self.assertTrue(audit["feasible"])
            self.assertEqual(run.carbon_kg, audit["carbon"]["total_kg"])

    def test_live_cpsat_solve_endpoint(self) -> None:
        ok, err = check_cp_sat_runtime()
        if not ok:
            self.skipTest(f"OR-Tools runtime unavailable here: {err}")
        initial = self._get_json("/api/optimizer")
        solved = self._post_json("/api/optimize", {"time_limit_seconds": 10})
        self.assertIsNotNone(solved["best"])
        start_kg = initial["official_carbon"]["total_kg"]
        if initial["best"]:
            start_kg = min(start_kg, initial["best"]["carbon_kg"])
        self.assertGreaterEqual(solved["search_savings_kg"], 0)
        self.assertEqual(start_kg - solved["best"]["carbon_kg"], solved["search_savings_kg"])
        impact = solved["event_impact"]["6810966"]
        self.assertEqual(solved["best"]["carbon_kg"], solved["active_carbon"]["team_kg"])
        self.assertEqual(impact["original_team_kg"], solved["official_carbon"]["team_kg"])
        self.assertEqual(impact["compared_team_kg"], solved["best"]["carbon_kg"])
        self.assertEqual(impact["original_event_kg"] - impact["compared_event_kg"], impact["saved_kg"])
        self.assertEqual(impact["saved_kg"], solved["event_impact"]["6000000"]["saved_kg"])
        self.assertGreater(impact["original_event_kg"], solved["event_impact"]["6000000"]["original_event_kg"])
        original = self._get_json("/api/optimizer?view=original")
        self.assertIsNone(original["best"])
        self.assertIsNone(original["reference"])
        self.assertEqual(original["active_carbon"], original["official_carbon"])
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/download?kind=official") as resp:
            official_rows = list(csv.DictReader(io.StringIO(resp.read().decode())))
        self.assertEqual(len(original["schedule_rows"]), 104)
        self.assertEqual(
            {r["match_id"]: r["venue_id"] for r in original["schedule_rows"]},
            {r["match_id"]: r["venue_id"] for r in official_rows},
        )
        self.assertEqual(
            {r["team"]: r["original_km"] for r in solved["team_breakdown"]},
            {r["team"]: r["team_geodesic_km"] for r in original["team_breakdown"]},
        )
        self.assertIn(solved["best"]["status"], ("FEASIBLE", "OPTIMAL", "SAVED_FEASIBLE", "FEASIBLE_INCUMBENT"))
        for city in solved["city_stage_load"]:
            self.assertGreaterEqual(city["total"], 4)
            self.assertLessEqual(city["total"], 9)
            self.assertLessEqual(city["late_ko_matches"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
