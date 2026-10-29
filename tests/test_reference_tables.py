"""
============================================================
test_reference_tables.py — Validates Reference Data Integrity
============================================================
PURPOSE:
    Automated tests that run via `make test` to catch data
    problems BEFORE the pipeline runs. If any test fails,
    it means our reference data is corrupted or incomplete.

RUN: python -m pytest tests/ -v --tb=short
============================================================
"""

import pandas as pd
import pytest
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")


class TestVenueLookup:
    """Tests for dim_worldcup_venues_2010_2026.csv"""
    
    def setup_method(self):
        """Load the venue table before each test."""
        filepath = os.path.join(REFERENCE_DIR, "dim_worldcup_venues_2010_2026.csv")
        self.venues = pd.read_csv(filepath)
    
    def test_total_row_count(self):
        """We must have exactly 58 venue rows (10+12+12+8+16)."""
        assert len(self.venues) == 58, f"Expected 58 rows, got {len(self.venues)}"
    
    def test_venues_per_tournament(self):
        """Each tournament must have the correct venue count."""
        expected = {2010: 10, 2014: 12, 2018: 12, 2022: 8, 2026: 16}
        actual = self.venues.groupby("tournament_year")["venue_id"].count().to_dict()
        for year, count in expected.items():
            assert actual.get(year) == count, f"{year}: expected {count}, got {actual.get(year)}"
    
    def test_no_missing_coordinates(self):
        """Every venue must have GPS coordinates."""
        assert self.venues["venue_lat"].notna().all(), "Some venues have missing latitude"
        assert self.venues["venue_lon"].notna().all(), "Some venues have missing longitude"
    
    def test_latitude_range(self):
        """Latitude must be between -90 and 90 degrees."""
        assert (self.venues["venue_lat"] >= -90).all(), "Latitude below -90 found"
        assert (self.venues["venue_lat"] <= 90).all(), "Latitude above 90 found"
    
    def test_longitude_range(self):
        """Longitude must be between -180 and 180 degrees."""
        assert (self.venues["venue_lon"] >= -180).all(), "Longitude below -180 found"
        assert (self.venues["venue_lon"] <= 180).all(), "Longitude above 180 found"
    
    def test_unique_venue_ids(self):
        """All venue_id values must be unique."""
        assert self.venues["venue_id"].is_unique, "Duplicate venue_id found"
    
    def test_all_have_airport_iata(self):
        """Every venue must have an airport IATA code."""
        assert self.venues["airport_iata"].notna().all(), "Some venues missing airport IATA"
    
    def test_qatar_uses_single_airport(self):
        """All Qatar 2022 venues should use DOH as their airport."""
        qatar = self.venues[self.venues["tournament_year"] == 2022]
        assert (qatar["airport_iata"] == "DOH").all(), "Qatar venues should all use DOH airport"
    
    def test_2026_has_three_countries(self):
        """2026 must have USA, Canada, and Mexico venues."""
        hosts_2026 = self.venues[self.venues["tournament_year"] == 2026]
        countries = set(hosts_2026["country"].unique())
        assert "USA" in countries, "Missing USA venues for 2026"
        assert "Canada" in countries, "Missing Canada venues for 2026"
        assert "Mexico" in countries, "Missing Mexico venues for 2026"


class TestEmissionFactors:
    """Tests for dim_emission_factors.csv"""
    
    def setup_method(self):
        filepath = os.path.join(REFERENCE_DIR, "dim_emission_factors.csv")
        self.factors = pd.read_csv(filepath)
    
    def test_has_all_transport_modes(self):
        """Must have factors for Same_Venue, Ground, and Air modes."""
        modes = set(self.factors["haul_class"].unique())
        required = {"Same_Venue", "Ground_Bus", "Short_Haul_Air", "Medium_Haul_Air", "Long_Haul_Air"}
        assert required.issubset(modes), f"Missing modes: {required - modes}"
    
    def test_no_negative_factors(self):
        """Emission factors cannot be negative."""
        assert (self.factors["defra_factor_kg_per_km"] >= 0).all(), "Negative DEFRA factor found"
        assert (self.factors["epa_factor_kg_per_km"] >= 0).all(), "Negative EPA factor found"
    
    def test_same_venue_is_zero(self):
        """Same_Venue mode should have zero emissions."""
        same = self.factors[self.factors["haul_class"] == "Same_Venue"]
        assert (same["defra_factor_kg_per_km"] == 0).all(), "Same_Venue should be 0"
    
    def test_air_higher_than_ground(self):
        """Air emissions should be higher than ground."""
        ground = self.factors[self.factors["haul_class"] == "Ground_Bus"]["defra_factor_kg_per_km"].values[0]
        short_air = self.factors[self.factors["haul_class"] == "Short_Haul_Air"]["defra_factor_kg_per_km"].values[0]
        assert short_air > ground, "Air emission factor should be higher than ground"


class TestTournamentMacro:
    """Tests for dim_tournament_macro.csv"""
    
    def setup_method(self):
        filepath = os.path.join(REFERENCE_DIR, "dim_tournament_macro.csv")
        self.macro = pd.read_csv(filepath)
    
    def test_five_tournaments(self):
        """Must have exactly 5 tournament rows."""
        assert len(self.macro) == 5, f"Expected 5 tournaments, got {len(self.macro)}"
    
    def test_correct_years(self):
        """Must cover 2010, 2014, 2018, 2022, 2026."""
        expected_years = {2010, 2014, 2018, 2022, 2026}
        actual_years = set(self.macro["tournament_year"].unique())
        assert expected_years == actual_years, f"Expected {expected_years}, got {actual_years}"
    
    def test_match_counts(self):
        """Historical tournaments = 64 matches, 2026 = 104."""
        for _, row in self.macro.iterrows():
            if row["tournament_year"] <= 2022:
                assert row["matches"] == 64, f"{row['tournament_year']} should have 64 matches"
            else:
                assert row["matches"] == 104, "2026 should have 104 matches"
    
    def test_2026_has_48_teams(self):
        """2026 expanded to 48 teams."""
        row_2026 = self.macro[self.macro["tournament_year"] == 2026]
        assert row_2026["teams"].values[0] == 48, "2026 should have 48 teams"


# ----------------------------------------------------------
# Run tests
# ----------------------------------------------------------
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
