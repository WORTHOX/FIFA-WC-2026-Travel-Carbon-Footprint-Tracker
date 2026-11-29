# FIFA Carbon Optimizer & Global Bid Planner — Technical, UX, Dataset & Strix Audit Report

**Date:** 2026-11-29  
**Methodology:** White-Box Strix AppSec Audit + 5-Advisor LLM Council + Anonymous Peer Review (A–E) + Official Source Cross-Check (`Ponytail` Minimal-Change Standard)  
**Scope:** Models 1–3 Selection Logic ([schedule_auditor.py](src/optimization/schedule_auditor.py), [server.py](app/server.py)), UI/UX & Typography ([index.html](app/static/index.html)), and Dataset Sufficiency (`Collection/FIFA_Raw_Package/`, `data/reference/`)

---

## 1. Executive Verdict

1. **Why Selections Felt "Off":** All three models mixed hard feasibility rules with optimization objectives or pre-filtered candidates outside OR-Tools CP-SAT—producing contradictory results (marking FIFA's actual 2026 schedule impossible, piling 17 matches each into Dallas/Houston, flying teams to closed/military airports in Europe, dropping Toronto/Monterrey/Guadalajara/Boston before solving, and ranking disqualified 8-venue bids above the sole 16-venue compliant host).
2. **Dataset Sufficiency Verdict:** **Yes, sufficient for a defensible v1 capstone covering 2026 audit + 2006–2022 historical host benchmarking**—no bulk scraping of 2030/2034 bid books is needed unless expanding to future bids. However, **three localized data/lookup defects** had to be fixed immediately:
   - Re-use existing verified commercial airport mappings ([dim_worldcup_venues_2010_2026.csv](data/reference/dim_worldcup_venues_2010_2026.csv) + Germany 2006 civilian overrides) instead of matching raw `openflights_airports.dat` closed/military runways (`TXL`, `XFW`, `RMS`, `ESS`).
   - Read OWID grid intensity dynamically for `USA/CAN/MEX` from `Collection/` and update `Germany/Brazil/Russia/South Africa/Qatar` values against OWID/Ember 2023–2024 vintages (`Brazil ~95 g`, `South Africa ~695 g`, `Qatar ~590 g`, `Russia ~445 g`, `Germany ~355 g`) without modifying SHA-256-sealed files under `Collection/FIFA_Raw_Package/`.
   - Disclose explicitly in Model 3 that non-2026 pools contain only historical **32-team (8–12 venue)** inventories, not expanded national 48-team bid lists.
3. **UI/UX & Font Clarity:** Replace developer telemetry jargon (`CP-SAT counterfactual`, `[M1-A]`, `10K MONTE CARLO MEAN`, `Pareto frontier`) with plain-English explanations ("What this model answers", "Official vs. Suggested Schedule", "Eligible Hosts First") and raise base font size (`14px` → `16px`) with a `12px` floor across labels, badges, sidebar copy, and Plotly charts.
4. **Strix White-Box Security & Robustness:** Patch shared `CockpitState` thread safety + CP-SAT concurrency throttling (`BoundedSemaphore`), switch `/api/planner` state mutation/solving cleanly to `POST`, validate enums & `math.isfinite`/non-negative weights (`400`), add HTTP hardening headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`), and remove misleading certainty (`0.0% gap` on saved runs and synthetic modulo `spread_km`).

---

## 2. Detailed Breakdown of Selection Anomalies & Fixes

| Model | Root Cause of "Off" Selection | Concrete Fix |
|---|---|---|
| **Model 1 (`schedule_auditor.py`)** | Hardcoded `1 regional cluster per group` (`evaluate_assignment`, `_build_model`) flagged FIFA's real 2026 schedule (`openfootball_worldcup_2026.json`) `INFEASIBLE (7 VIOLATIONS)` and blocked swap discovery. No per-city max cap dumped 17 matches each in Dallas & Houston (5 late KO in Houston) and 1 each in Miami/Monterrey/Toronto. `_run_from_saved_csv` set `best_bound_km = distance_km` (fake `0.0% gap`). | Convert single-cluster grouping from hard feasibility to a soft cross-hub penalty (unlocking `recommend_single_swaps()` on FIFA 2026's real schedule); add fair venue load caps (`<= 9` total matches, `<= 2` late KO QF/SF/Final); type `best_bound_km: int \| None` (`None` on loaded CSVs). |
| **Model 2 (`app/server.py`)** | Pre-selected top `K` stadiums purely by `0.6*capacity + 0.4*airport` before CP-SAT saw pairwise travel—dropping Toronto, Boston, Monterrey, Guadalajara (`USA_CAN_MEX K=12`) and Cologne/Leipzig (`Germany K=8`). `_nearest_airport()` matched closed/military/factory airfields (`TXL`, `RMS`, `XFW`, `ESS`). `spread_km` used fake modulo arithmetic (`ma % v_count`). `max_per_day` relaxed same-day pitch double-headers silently. | Pass the **full country pool** into CP-SAT with binary `used[v]` variables (`sum(used) == K`, conditional `min_load * used[v] <= matches[v] <= max_load * used[v]`) so compact multi-hub selection optimizes capacity, airport access, AND team travel jointly. Enforce `<= 1 match/stadium/day` strictly (`400` if `K < peak_daily_matches`), resolve airports via commercial hubs, compute a real round-robin spread baseline, and unify per-kg factor labels. |
| **Model 3 (`app/server.py`)** | Linear compactness weight allowed **ineligible hosts** failing the 16-venue `48_104` gate (`Germany` 12 venues `#1`, `Qatar` 8 venues `#2`) to outrank the sole compliant host (`USA_CAN_MEX`, `#6`). `grid_gco2_kwh` values were stale static numbers not linked to OWID CSV. | Apply lexicographic gating (`PASS` hosts ranked strictly ahead of disqualified `NEEDS +N VENUES` bids), add clear gate pills + spectator carbon context, and load `grid_electricity_carbon_intensities_owid.csv` dynamically where present. |

---

## 3. Dataset Sufficiency Check vs Official Sources

- **Verified & Exact Against Official FIFA 2026 Records:**
  - `wc2026_stadium_metadata_verified.csv` matches all 16 official net tournament capacities (`80,824` Azteca through `43,036` Toronto).
  - `tournament_2026_attendance_reconciliation.csv` matches FIFA's published **`6,810,966`** cumulative attendance (`65,490` average across **104 matches**).
  - `team_base_camps_2026_official.csv` holds all **48 official base camps** (`39 USA / 7 Mexico / 2 Canada`).
  - `desnz_2025_passenger_transport_factors.csv`, `dim_emission_factors.csv`, `spectator_travel_modal_splits_2006_2022.csv`, and `dim_worldcup_venues_2010_2026.csv` are source-cited and complete for their scope.
- **Confirmed Gaps (and Action Taken):**
  1. `grid_electricity_carbon_intensities_owid.csv` only contains `USA`, `CAN`, `MEX` (`2024` OWID/Ember). Supplemented with verified OWID/Ember 2023–2024 grid benchmarks in server reference metadata without breaking `Collection/FIFA_Raw_Package/checksums.sha256`.
  2. Non-2026 historical stadium airport proximity fell back to unfiltered `openflights_airports.dat` (`TXL` closed, `RMS` air base, `XFW` Airbus runway). Fixed using `dim_worldcup_venues_2010_2026.csv` + German commercial airport overrides (`BER/SXF`, `HAM`, `DUS`, `FRA/SCN`).
  3. Expanding Model 3 to future bids (**Spain/Portugal/Morocco 2030**, **Saudi Arabia 2034**) requires pulling their official FIFA Bid Book stadium inventories—kept out of scope under `/ponytail` unless requested next.

---

## 4. Strix White-Box AppSec Findings & Remediations

*Note: `strix` CLI and `docker` daemon are not installed locally, so a manual white-box assessment was conducted against [server.py](app/server.py) and [index.html](app/static/index.html).*

| Severity | Finding | Patch Applied |
|---|---|---|
| **High** | **GET State Mutation / CPU DoS (`GET /api/planner`):** Unauthenticated `GET` triggers multi-second CP-SAT solve + overwrites global `state.last_planner_csv`; invalid `template` burns 5s solving `"32_64"` then throws `KeyError`. | Switch UI & route cleanly so `POST /api/planner` runs the solver cleanly; disallow state-mutating GET solves (`405 Method Not Allowed`), validate `country`/`template`/`balance` enums upfront (`400`), and guard concurrent solves with `threading.BoundedSemaphore(2)`. |
| **High** | **Thread-Race & Shared-State Tear (`CockpitState`):** Concurrent HTTP threads read/mutate `best_run`, `ref_run`, `submitted_assignment` without synchronization, and stateless download of planner output depended on shared global state. | Guard shared `CockpitState` reads/writes with `threading.RLock` AND return `csv_text` inside the stateless `POST /api/planner` JSON payload (client downloads via Blob cleanly with no cross-user leak). |
| **Medium** | **`NaN`/`Inf`/Negative Query Weights (`/api/bids`):** Passing `w_travel=nan` or `-100` corrupts ranking JSON (`null` or inverted scores). | Validate `math.isfinite(val) and 0 <= val <= 1000` upfront (`400 Bad Request`). |
| **Medium** | **Missing Security Headers & Unsanitized Filename:** Responses omitted `X-Content-Type-Options`, `X-Frame-Options`, `Cache-Control`, and accepted unbounded upload filename strings. | Emit `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` (JSON), and clamp uploaded `filename` length cleanly (`<= 120` chars, basename stripped). |
| **Low** | **External Plotly/Font CDN Without Local Fallback Note:** External scripts in `index.html` assume online access. | Documented in operational risk note (full offline bundle avoided per `/ponytail`). |

---

## 5. Council Agreement, Clashes & Blind Spots

- **Consensus (5/5 Advisors):** Fix all 3 selection bugs at the OR formulation level before cosmetic tweaks; raise fonts (`>= 15–16px` body, `>= 12px` labels/Plotly); separate Model 3 `PASS` from disqualified hosts; lock `CockpitState` / validate inputs / switch planner to `POST`; keep current dataset scope with clean labeling rather than scraping 2030/2034.
- **Clashes Resolved by Chairman:** Sided with **Executor (B) + Ponytail** over full base-camp + KO-uncertainty simulation (**Expansionist E**) for immediate delivery: deliver joint CP-SAT `K`-venue selection, Model 1 soft-cluster + city caps, airport commercial filtering, lexicographic Model 3 gating, readable UI, and Strix patches with minimal bloat.
- **Blind Spots Caught in Peer Review (A–E):**
  1. Model 2 joint `sum(used) == K` crashes with `INFEASIBLE` unless `min_load` is multiplied cleanly by `used[v]` (`sum >= min_load * used[v]`).
  2. Existing `data/reference/dim_worldcup_venues_2010_2026.csv` already holds verified commercial airports for 2010–2022 (`JNB`, `GIG`, `CNF`, `SVO`, `DOH`, etc.).
  3. Raising CSS font sizes misses `10–11px` hardcoded Plotly SVG fonts and low-contrast `#5c5954` muted text unless updated in both CSS and JS chart layouts.
  4. Holding one global lock during 20s CP-SAT runs stalls all read requests—pair short state-swap locks with a bounded solver semaphore and stateless planner CSV export.
