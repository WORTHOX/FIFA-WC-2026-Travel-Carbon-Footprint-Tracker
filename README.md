# FIFA World Cup 2026 — Travel & Carbon Footprint Tracker 🌍✈️

**Team 4 (PID-4): Prisha Kumar, Aryan Dalvi, Sumit Prasad, Atharva Baikar**  
**M.Tech AIML Capstone Project — Longitudinal Multi-Tournament Analysis (2010–2026)**

---

## 🎯 What This Project Does

Tracks and compares the **carbon footprint** of team and spectator travel across **five FIFA World Cups** (2010 South Africa → 2026 USA/CAN/MEX), using a Medallion Architecture data pipeline with Machine Learning optimization.

**Provisional prior estimate:** Earlier project scenarios reported regional hub clustering savings of **~1.14 Mt CO₂e (−14.7%)**. This estimate is pending reconciliation of schedule feasibility, emissions-factor units, and spectator assumptions; it is not the output of the new CP-SAT venue optimizer.

---

## 📁 Project Structure

```
fifa-wc2026-carbon-tracker/
├── config.yaml                    # Central configuration
├── requirements.txt               # Python dependencies
├── Makefile                       # One-command pipeline automation
├── data/
│   ├── raw/                       # ← Put downloaded CSVs here
│   │   ├── results.csv            # Kaggle football results
│   │   ├── fifa_2026_schedule.csv # FIFA 2026 match schedule
│   │   ├── airports.dat           # OpenFlights airports
│   │   └── routes.dat             # OpenFlights routes
│   ├── reference/                 # Hand-built lookup tables
│   │   ├── dim_worldcup_venues_2010_2026.csv  (58 rows)
│   │   ├── dim_emission_factors.csv            (10 rows)
│   │   ├── dim_tournament_macro.csv            (5 rows)
│   │   └── fifa_2026_capacity_thresholds.csv   (indicative planning screens)
│   ├── bronze/                    # Raw → Parquet (immutable)
│   ├── silver/                    # Cleaned & transformed
│   └── gold/                      # Star Schema + DuckDB
├── src/
│   ├── extract/                   # Bronze layer scripts
│   │   ├── build_reference_tables.py
│   │   ├── stage_group_enricher.py
│   │   └── extract_all.py
│   ├── transform/                 # Silver & Gold layer
│   │   ├── bronze_to_silver.py    # ← Core pipeline (Haversine + Mode Switcher)
│   │   └── silver_to_gold.py      # Star Schema builder
│   ├── eda/                       # Statistical analysis
│   │   └── statistical_checks.py  # 6 EDA questions
│   ├── models/                    # ML & simulation
│   │   ├── spectator_model.py     # 6M spectator emissions + Monte Carlo
│   │   ├── knockout_simulator.py  # 2026 bracket resolution
│   │   ├── scenario_optimizer.py  # 3 what-if scenarios
│   │   └── train_rf_model.py      # Random Forest with LOTO CV
│   └── optimization/
│       └── schedule_auditor.py    # CP-SAT assignment, schedule checks, score and swaps
├── tests/                         # Automated validation
│   └── test_reference_tables.py   # 17 pytest assertions
├── notebooks/                     # Jupyter EDA notebooks
├── app/                           # Streamlit web app
└── docs/                          # Project deliverables & academic reports
    ├── SUMIT_PID4_PR.pdf          # Project Proposal (12 pages)
    ├── SUMIT_PID4_GR.pdf          # Group Review / Evaluation Sheet (1 page)
    ├── EDA_DES_PID4_final.pptx    # Evaluation Presentation Slides
    ├── FIFA_WC2026_Capstone_Defense_QA_Guide.md
    └── fifa_world_cup_2026_project_execution_procedure_manual.md
```

---

## 🚀 Quick Start

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

With dependencies installed, run `make app` to open the cockpit. Its 2026 and historical host inputs are included under `Collection/FIFA_Raw_Package/`. The following data setup is for rebuilding the historical pipeline.

### Step 2: Download Raw Data
Place these files in `data/raw/`:
1. **results.csv** — [Kaggle International Football Results](https://www.kaggle.com/datasets/martj42/international-football-results-from-1872-to-2017)
2. **airports.dat** — [OpenFlights Airports](https://raw.githubusercontent.com/jpatokal/openflights/master/data/airports.dat)
3. **routes.dat** — [OpenFlights Routes](https://raw.githubusercontent.com/jpatokal/openflights/master/data/routes.dat)
4. **fifa_2026_schedule.csv** — Extracted from [FIFA.com](https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/articles/match-schedule-fixtures-results-teams-stadiums)

### Step 3: Run the Full Pipeline
```bash
make all
```

This runs all 8 steps automatically:
1. ✅ Validate reference tables
2. ✅ Ingest raw data → Bronze (Parquet)
3. ✅ Transform Bronze → Silver (LAG + Haversine + Mode Switcher)
4. ✅ Build Gold Star Schema (DuckDB)
5. ✅ Run 6 statistical EDA checks
6. ✅ Run spectator model + Monte Carlo
7. ✅ Train Random Forest + run scenarios
8. ✅ Run the reference, travel-scenario and cockpit tests

### Step 4: Launch Dashboard
```bash
make app
```

### Run the 2026 Venue Assignment Optimizer
The cockpit compares the reconstructed 2026 grounds, validated CSV venue assignments, and solver suggestions using the same travel scenario. Run `make optimize` to regenerate the feasible low- and high-carbon CSVs in `results/schedule_optimizer/`. The national planner also exports its first feasible reference schedule and its suggestion for the selected host, K and format.

[Scenario settings](data/reference/travel_scenario.json) specify the minimum interval between stadium kickoffs (48 hours by default), illustrative home airports and a cohort of 1,000 repeat supporters per team. Restart the app and regenerate schedules after editing these settings. The national planner uses one host gateway for its unnamed teams and a fixed 18:00 UTC kickoff for template dates. Both models count one arrival, successive match journeys, and one return per cohort and delegation. They use the [project's factor table](data/reference/dim_emission_factors.csv), with coach/occupied car below 150 km, and charter/economy short-, medium- or long-haul air above that threshold. Ground distance uses a 1.2 multiplier. The objective sums kg CO₂e rounded per component per leg. Outputs are scenario estimates. Actual ticket-holder origins, rail timetables, base-camp detours and local matchday travel remain outside the calculation.

The score compares combined scenario emissions between feasible endpoints. An unknown solver bound means the improvement has no optimality certificate. The separate attendance simulation assumes two matches per visitor by default and is excluded from the schedule score.

---

## 📊 Data Sources

| # | Source | Rows | License |
|---|--------|------|---------|
| DS-1 | FIFA 2026 Match Schedule | 104 | Fair use |
| DS-2 | Kaggle Football Results (1872–2024) | ~47,000 | CC BY-SA 4.0 |
| DS-3 | OpenFlights airports.dat | ~7,698 | Open Data |
| DS-4 | OpenFlights routes.dat | ~67,663 | Open Data |
| DS-5 | UK DEFRA GHG Conversion Factors 2025 | — | Open Government |
| DS-6 | US EPA GHG Emission Factors Hub | — | Public Domain |

---

## 🏗️ Architecture: Medallion Pattern

```
Raw CSVs → [Bronze: Parquet] → [Silver: LAG + Haversine] → [Gold: Star Schema + DuckDB]
                                                                    ↓
                                                          Power BI / Streamlit
```

---

## 📈 Key Results

| Tournament | Host | Teams | Total CO₂e |
|-----------|------|-------|------------|
| 2010 | South Africa | 32 | ~2.75 Mt |
| 2014 | Brazil | 32 | ~2.72 Mt |
| 2018 | Russia | 32 | ~2.16 Mt |
| 2022 | Qatar | 32 | ~3.63 Mt |
| 2026 | USA/CAN/MEX | 48 | ~7.77 Mt |

### 2026 Scenario Comparison
| Scenario | CO₂e | Change |
|----------|------|--------|
| Official | 7.77 Mt | Baseline |
| Regional Hub Clustering | 6.63 Mt | **−14.7%** |
| Rail Shift | 7.74 Mt | −0.45% |

---

## 📄 Project Deliverables & Academic Documentation

All submission artifacts are available in the [`docs/`](docs/) directory:

- 📑 [**Project Proposal (PID-4)**](docs/SUMIT_PID4_PR.pdf) — Complete 12-page proposal covering problem statement, literature survey, data architecture, exploratory data analysis plan, and technology justification.
- 📋 [**Group Review & Evaluation Sheet**](docs/SUMIT_PID4_GR.pdf) — 1-page institutional evaluation sheet with project abstract, team metadata, and presentation geotag documentation.
- 📊 [**Capstone Defense Presentation**](docs/EDA_DES_PID4_final.pptx) — Slide deck for project evaluation and viva defense.
- 📖 [**Defense Q&A Guide**](docs/FIFA_WC2026_Capstone_Defense_QA_Guide.md) — Comprehensive technical guide for oral defense and review questions.
- 🛠️ [**Execution Procedure Manual**](docs/fifa_world_cup_2026_project_execution_procedure_manual.md) — End-to-end data pipeline operations and architecture runbook.

