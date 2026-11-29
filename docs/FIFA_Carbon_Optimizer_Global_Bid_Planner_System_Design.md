# FIFA Tournament Carbon Optimizer & Global Bid Planner

## System Design Draft

**Status:** Architecture proposal with the first fixed-host allocator slice implemented; remaining product and data-source decisions are open  
**Scope:** Schedule evaluation, venue/match assignment, and candidate bid feasibility  
**Implementation status:** Added `src/optimization/schedule_auditor.py`: a 2026 CP-SAT venue allocator, indicative capacity-rule registry, schedule feasibility and distance audit, uploaded-schedule scoring/swap suggestions, and a Streamlit workflow. Current output is team great-circle distance only; validated emissions, fan-demand ML, and global bid planning remain unimplemented.

## 1. Executive design

Build one shared **Hybrid ML + Operations Research Carbon-Reduction Decision Engine** with two primary workflows and one planning extension:

1. **Mode A — Schedule Suitability Auditor / Expectation Meter.** Evaluate a supplied schedule or verified tournament preset for a fixed host. Estimate team and spectator emissions, compare the submitted schedule with a feasible unclustered reference and the best solver result found, show a 0–100 score and uncertainty range, and recommend legal match/venue swaps.
2. **Mode B — Carbon-Aware Auto-Planner / National Tournament Architect.** Given a host country or coalition, teams, desired venue count `K`, and a competition template, discover and screen candidate cities/stadiums, form regional hubs, calculate team and supporter origin-affinity costs, and optimize assignments subject to sport, capacity, travel, rest, booking, and fairness constraints.
3. **Global Bid Feasibility & Country Ranker.** Run the same Mode B workflow across an explicit list of candidate countries or coalitions and compare readiness, emissions, cost, access, and evidence gaps. It reports trade-offs and a Pareto set; it does not claim a globally optimal host from incomplete or arbitrarily weighted data.

The shared engine contains sourced canonical data, fan-demand/origin estimation, deterministic multimodal emissions costing, and constrained optimization. ML estimates uncertain fan demand/origin/mode distributions only where usable historical labels exist; the optimizer consumes those predictions as expected costs or scenarios. The first deliverable should be Mode A on a complete schedule preset, followed by Mode B for a configured format. The current CP-SAT script is a useful venue-assignment prototype, but it is not yet the shared team-and-spectator carbon optimizer and is not connected to the medallion pipeline.

```mermaid
flowchart TD
  A[Mode A: Schedule audit] --> CORE[Shared demand, emissions and OR engine]
  B[Mode B: Host tournament planner] --> CORE
  C[Country/coalition comparison] --> B
  SRC[Versioned sources and evidence] --> CORE
  CORE --> OUT[Scores, scenarios, assignments, maps and constraints]
```

### Claims that need correction in the current project narrative

- **The official 2026 schedule did contain venue allocations.** FIFA published match dates, venues, and kick-off times for all 104 matches. The project’s `fifa_2026_pre_tournament_schedule.csv` has blank `city` and `stadium` fields, so that file is incomplete or transformed incorrectly; it does not show that FIFA left those fields blank. Preserve the FIFA schedule as the actual-schedule baseline and label any reallocation as a counterfactual. [FIFA’s schedule release](https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/articles/fifa-world-cup-26-match-schedule-revealed) · [Updated schedule with venues and kick-off times](https://ipt.fifa.com/organisation/media-releases/updated-world-cup-2026-match-schedule-venues-kick-off-times-104-matches)
- **The current local “pre-tournament” CSV needs a version audit.** Its knockout rows contain named teams, while a pre-tournament template should represent unresolved bracket positions as slots. Keep separate artifacts for the official pre-event schedule, the final played schedule, and the optimizer’s proposed schedule.
- **The proposed capacity rules are not a complete FIFA compliance specification.** FIFA’s 2026 bidding guide lists indicative minimum net capacities of 40,000 for group-stage, Round of 32, Round of 16, quarter-final and third-place matches; 60,000 for semi-finals; and 80,000 for the opening match and final. The guide also says this is an indicative snapshot and that definitive hosting requirements are provided separately. In particular, the proposed 60,000 quarter-final floor is not the figure shown in that guide. Do not reuse 2026 thresholds as 2030 or universal rules without the applicable event documents. [FIFA 2026 bidding guide](https://img.fifa.com/image/upload/hgopypqftviladnm7q90.pdf)
- **The “14 venues across 10 cities” and “90 minutes from a Category A airport” values need source verification.** Until the exact applicable hosting rule is located, treat these as configurable screening policies, not FIFA rules.
- **A baseline that pins every group to one stadium is not a fair comparator** if it violates venue booking, pitch recovery, security, or simultaneous-match constraints. Do not remove teams with zero baseline travel to make the percentage look better; zero inter-city travel is a valid observation for that scenario. Compare schedules that satisfy the same declared constraints and show per-team increases as well as reductions.
- **The currently reported prototype totals are provisional until reproduced under aligned assumptions.** The project summary reports 140,031 km / 201.1 tCO2e for a baseline and 56,395 km / 54.4 tCO2e for an optimized assignment (83,636 km and 146.7 tCO2e lower). Preserve these as reported outputs, but reconcile distance definitions, flight/emissions factors, trip boundaries, and schedule feasibility before treating the 59.7% distance and 73.0% emissions reductions as validated. The reported Brazil, Croatia, and Sweden increases are useful per-team diagnostics; the “66% among teams with baseline travel” figure must not replace the all-team result because excluding zero-travel teams changes the comparison population.
- **Rail and airport candidates must be feasible network options.** A track on OpenRailwayMap does not prove a passenger service, usable capacity, or a journey time. A nearby airport does not prove scheduled service, route frequency, or charter capacity. Great-circle distances are useful lower bounds, not door-to-door journey estimates.
- **The proposed weighted stadium score is a policy choice, not a measured truth.** Weights such as 40/25/15/10/10 must be user-configurable and sensitivity-tested. Show component metrics and Pareto trade-offs alongside any combined score.

## 2. Goals and boundaries

### Goals

- Estimate team and spectator travel emissions for a schedule with documented assumptions and uncertainty.
- Assign matches to venues under versioned competition, capacity, booking, rest, transport, and fairness constraints.
- Explain which constraints bind, which inputs are missing, and why a proposed swap improves or worsens the result.
- Compare candidate host territories using a transparent feasibility screen and multi-criteria results.
- Preserve raw data snapshots, source metadata, and reproducible output versions.

### Out of scope for the first release

- Declaring a country officially FIFA-compliant or predicting which country FIFA will select.
- Generating a complete qualification process or inventing a draw. The competition format and draw/bracket rules are explicit inputs or approved templates.
- Treating planning assumptions, proxy factors, generated schedules, or model outputs as measured travel data.
- Claiming that a match assignment is a theoretical global minimum when the solver returns only a feasible incumbent.

## 3. Product modes and contracts

### Mode A — Schedule Carbon Auditor

**Inputs**

- Host territory, event edition/format, and venue inventory.
- Schedule version: pre-event plan, actual schedule, or user-uploaded schedule.
- Match ID, date/time/timezone, stage, group or bracket slot, participants when known, venue, and capacity requirements.
- Emission-factor vintage and scope; team movement assumptions; spectator-origin and mode-share scenarios.
- A 2010–2026 preset only when the edition’s actual match-to-venue mapping is present and verified; otherwise mark the preset incomplete instead of silently filling locations.

**Processing**

- Validate match counts, duplicate IDs, participant/slot consistency, venue eligibility, and missing locations.
- Calculate a deterministic emissions baseline and uncertainty scenarios.
- Re-optimize venue assignments while holding protected schedule attributes fixed.
- Generate legal single- and multi-match swap candidates and recalculate their effects.

**Outputs**

- Emissions by component: team movements, international spectator arrivals, inter-city spectator travel, local access, and optional venue operations.
- Schedule score relative to an explicitly named feasible reference and best solver solution found.
- Feasibility violations, solver status/bound/gap, uncertainty range, and ranked actionable swaps.
- Downloadable CSV and map data.
- Separate submitted/official, feasible-unclustered-reference, and optimized schedules. “Unclustered” is a comparator label, not a proven maximum-emissions “worst” case.

Define the 0–100 score only when the reference is feasible and has higher emissions than the best result:

`score = 100 × clip((E_reference − E_submitted) / (E_reference − E_best_found), 0, 1)`

If `E_reference <= E_best_found`, return “not scoreable.” If the submitted schedule is below `E_best_found`, flag a model, data, or solver-bound inconsistency and investigate it. Label `E_best_found` as a proven optimum only when the solver returns `OPTIMAL`. Show team travel, international fan air, domestic fan air, rail/road, and optional venue operations separately; never hide assumptions behind the score.

### Mode B — National Tournament Architect

**Inputs**

- One host country or a user-defined host coalition.
- Tournament template: team count, groups, match count, stages, bracket slots, dates/duration, draw rules, rest rules, and venue requirements.
- Desired venue count `K`, candidate cities/stadiums, upgrade policy, minimum/maximum match loads, and optional user preferences.
- Team home-country codes and, where available, team base camps. Keep team origins separate from supporter origins.
- Supporter-origin affinity evidence by team/region (for example, ticket-buyer origin or surveys). If unavailable, accept an explicitly labeled proxy or run a range of origin scenarios.
- Airport-service and ground/rail-network coverage requirements; the user may set the evidence quality needed before a route is treated as feasible.

**Outputs**

- Candidate venue portfolio, exclusions, missing evidence, and upgrade needs.
- Match-to-venue assignment and, only when requested and sufficiently specified, a calendar assignment.
- Team and spectator travel estimates, fairness report, route map, and downloadable schedule.
- Team and supporter origin-affinity matrices, rest-day checks, venue booking/recovery checks, city match counts, and estimated savings versus the feasible unclustered reference.

The planner must not infer a World Cup format from a country name alone. The default 48-team/104-match template is a selectable template, not an implicit rule for any tournament.

### Origin affinity and regional hubs

Keep two different cost matrices:

- **Team movement:** team home/base camp to host, match-to-match travel, and return movement.
- **Supporter movement:** probability-weighted supporter origin countries/regions by team, likely arrival hubs, and trips between assigned fixtures.

For team `t`, origin region `o`, and host venue/hub `v`, an expected affinity cost can be written as `P(o | supporters of t) × expected supporters × feasible travel emissions(o, v)`. Aggregate for groups only after preserving each team’s distribution. A team’s home country is a fallback proxy, not measured supporter origin. Store source tier and confidence, then show scenario ranges where ticketing or survey data is missing.

Geographic clustering (K-Means, agglomerative, or graph partitioning) proposes hubs; it does not decide the final schedule. The optimizer must enforce venue availability, capacities, transport feasibility, group placement, rest, and fairness constraints.

### Mode C — Bid Feasibility & Country Ranker

**Inputs**

- A specified list of candidate countries or host coalitions; tournament template; policy weights; source-date and data-coverage requirements.

**Outputs**

- Hard-gate feasibility status and evidence citations per candidate.
- Carbon/access/readiness/cost/climate/sustainability risk profiles and missing-data indicators.
- Pareto frontier and optional user-weighted ordering with sensitivity analysis.

Do not automatically propose geopolitical coalitions in the first release. A coalition is a user-provided candidate because the planner cannot infer legal eligibility, political agreement, guarantees, visas, labor conditions, or public commitments from geospatial data.

The proposed stadium portfolio dimensions (capacity/readiness, connectivity, hospitality, legacy, climate resilience) belong in this scorecard. The proposed 40/25/15/10/10 weights are unvalidated preferences: show raw measures, allow user-selected weights, and report sensitivity/Pareto results. “Ready / expandable / deficient” tiers require sourced current capacity, expansion feasibility, cost, timeline, and embodied-carbon scenarios. An expansion estimate is not a confirmed upgrade plan.

## 4. Data and medallion architecture

```mermaid
flowchart LR
  SRC[Official and open sources] --> BR[Bronze snapshots + provenance]
  BR --> SI[Silver canonical entities and networks]
  SI --> DEM[Attendance and fan-demand scenarios]
  SI --> ML[Validated ML demand/origin estimates when labels exist]
  DEM --> ML
  DEM --> COST[Versioned multimodal travel and emissions cost engine]
  ML --> COST
  SI --> COST
  COST --> OPT[CP-SAT assignment and feasibility solver]
  OPT --> GO[Gold results, scorecards, metrics]
  GO --> UI[Auditor, Architect, Bid Ranker]
```

### 2026 input assets to reconcile

These are the five project datasets described in the current analysis. Ingestion should preserve their supplied versions and validate them against canonical IDs and official sources before use; filenames and row counts alone do not establish correctness.

| Dataset | Expected shape from the project inventory | Role and key checks |
|---|---:|---|
| `fifa_2026_pre_tournament_schedule.csv` | 104 × 11 | Match, date, round, group, team/bracket slots. Reconcile every row to the official pre-event venue schedule; keep actual played and proposed schedules separate. |
| `wc2026_stadium_metadata_verified.csv` | 16 × 38 | Candidate venues, capacity, coordinates, and region. Verify capacity definitions, coordinates, source dates, and the stated East/Central/West cluster labels. |
| `intercity_host_network_matrix.csv` | 256 × 5 | 16 × 16 host-city distance costs. Check complete city-pair coverage, zero diagonal, symmetry where intended, and retain geodesic distance as a lower bound rather than a travel itinerary. |
| `host_city_airport_mapping.csv` | 36 × 23 | Primary and alternate airport candidates. Validate airport identities, host-city mapping, service/charter evidence, and avoid treating airport presence as scheduled connectivity. |
| `stadium_airport_surface_distances.csv` | 36 × 20 | Stadium-to-airport ground access. Validate route endpoints, distance/time units, mode, and source; include it only when the selected airport and surface route are feasible. |

The prototype’s reported assignment and carbon totals should be reproducible from these versioned inputs plus an explicit factor/configuration snapshot. If the project workspace contains different or disconnected copies, the pipeline must record which copy and hash produced each result.

### Bronze: immutable source snapshots

Every source record should include `source_id`, publisher, URL, retrieval time, publication/version date, licence, file hash, and evidence tier. Keep pre-event and post-event schedules as separate snapshots. A checksum establishes byte integrity, not correctness of columns or claims.

### Silver: canonical entities and feasible networks

- **Matches:** stable match ID; competition/stage/group; time with timezone; participants or bracket slots; venue; schedule status/version.
- **Teams/nations:** FIFA code, ISO code, names/aliases, confederation, home-origin evidence, and separate team-base-camp locations where available. A single country centroid is only a coarse fallback; use origin distributions for spectator demand where evidence exists.
- **Venues:** stadium/city/country IDs, coordinates, event-specific operational capacity, source and confidence, pitch/roof/operations fields, availability, booking/recovery interval, current readiness, and upgrade scenario. Keep current capacity separate from hypothetical expanded capacity.
- **Airports and access:** airport IDs/codes, service evidence, passenger/route/connectivity data with coverage notes, and venue-airport road/transit times. Candidate-airport catalogues must not be treated as flight schedules.
- **Transport edges:** origin/destination, mode, route distance, door-to-door time, service date/time, capacity or frequency where known, emissions factor/source, and evidence quality. Keep `geodesic_km` as a separate lower-bound field.
- **Requirements registry:** event/version, requirement ID, exact source, quoted threshold/definition, applicability, hard/soft classification, effective date, and human review status.
- **Fan demand:** match attendance and spectator-origin/mode shares as measured, reported, modeled, or scenario-only values. Store confidence ranges and source citations.

### Gold: explainable decision products

- `fact_match_assignment` — submitted, reference, and optimized assignments.
- `fact_team_travel_leg` — base-camp/home-to-first-match, match-to-match, and final return legs.
- `fact_spectator_travel_scenario` — origin/mode/catchment-level estimates and ranges.
- `fact_emissions_by_component` — factor vintage, unit, scope, RF choice, and uncertainty.
- `fact_constraint_result` — pass/fail, violation magnitude, rule source, and solver status.
- `dim_venue_candidate`, `dim_team`, `dim_country`, `dim_date`, `dim_factor`, and `dim_source`.
- `gold_bid_scorecard` — component metrics, data coverage, user weights, Pareto group, and sensitivity range.

## 5. Emissions and demand model

### Deterministic travel accounting

Calculate emissions from activity × factor with explicit units and boundaries. For a route, record passengers or vehicle occupancy, mode, distance basis, factor vintage, direct/upstream boundary, and radiative-forcing choice. Do not mix passenger-kilometre, vehicle-kilometre, aircraft/charter totals, or a whole-team factor without an explicit conversion.

Team itinerary accounting must include approach to the first match, each subsequent match leg, and return after elimination/final. For an unknown bracket, use bracket scenarios with probabilities or report a conditional range; do not assign fictional knockout participants and call the result actual.

### Spectator demand

Build a layered scenario model:

1. Use verified match attendance where available.
2. Use published ticket-buyer origin or representative survey evidence only at the detail level actually published.
3. Estimate destination/catchment and domestic match-to-match travel separately from international arrival.
4. Represent missing origin shares, repeats across matches, mode choice, occupancy, and return-trip behavior as uncertainty parameters.
5. Report low/base/high or probabilistic ranges and run sensitivity analysis.

Do not count every match attendance as a unique traveler. Do not hard-code the 85–88% claim or a single global modal split. Add ML only after target labels and a held-out validation design exist; a hierarchical or gravity-style demand model may be tested before gradient boosting or Random Forest. Historical World Cup samples cover only a small number of host geographies, so validate by holding out entire tournaments or host regions where possible and publish the narrow scope of any generalization claim. Synthetic schedules generated by the same deterministic cost model are useful for solver stress tests, but are not independent observed labels for training or validating an emissions-prediction model.

### Rail/air/road choice

For every mode, first establish feasibility, then compare door-to-door emissions and time. Rail requires a usable service, timetable, capacity, transfer/access legs, and schedule compatibility. Air requires route evidence or a clearly labeled charter assumption. Road distance and time should use a road network, not Haversine multiplied by one constant. If only a proxy is available, keep it visible as a proxy and show its impact in sensitivity analysis.

## 6. Optimization model

### Decision variables

- `x[m,v] = 1` when match `m` is assigned to venue `v`.
- `y[v] = 1` when venue `v` is selected in the candidate portfolio.
- Optional `z[m,t]` for a match time slot if calendar planning is in scope.

### Hard constraints

- Each match receives exactly one eligible venue.
- Venue eligibility follows the selected event’s versioned requirement registry; no thresholds are embedded in solver code.
- Portfolio contains `K` unique venues if the user requires exactly `K`.
- Stadium booking and recovery intervals do not overlap, including the configured pitch/event turnaround buffer.
- Venue/city match load stays within declared minimum/maximum and capacity/access constraints.
- Teams cannot be assigned two simultaneous matches; rest and travel-time constraints apply to known team paths.
- Group/seed/bracket invariants are preserved. Unknown knockout paths are evaluated as scenarios or robust constraints.
- Mode assignments are allowed only when transport service/capacity assumptions say they are feasible.

### Objective and fairness

Use a declared multi-component objective. A reporting ledger should keep at least `E_total = E_team_initial + E_team_inter_match + E_team_return + E_fan_international + E_fan_domestic_intercity + E_fan_local` separate, with venue operations optional and clearly scoped. The optimizer may minimize a documented weighted or lexicographic combination of expected emissions, access/time, and cost, while uncertainty scenarios show how rankings change. Do not invent spectator counts to make the objective complete: unavailable components remain missing or scenario-based. Keep hard compliance gates separate from soft objectives. Add fairness measures such as maximum team travel, variance/regret by team, city match-load balance, and supporter access; expose weights or use an epsilon-constraint/Pareto approach instead of hiding policy in one constant. Keep operational event requirements separate from the architecture's configurable maximum match-load or venue-count preferences.

The current CP-SAT prototype’s 180-second `FEASIBLE` output can be described as a feasible candidate, not an absolute minimum. Its existing team-only distance objective and output report should not be combined with the app’s 7.77 Mt tournament estimate until factor scope and boundaries match.

## 7. Bid screen and venue scoring

Apply this order:

1. **Evidence sufficiency:** flag missing or stale capacity, airport, transit, climate, hotel, cost, or legal data.
2. **Hard event-specific gates:** requirements copied into the reviewed requirements registry for the target event.
3. **Operational feasibility:** transport, venue availability, schedule capacity, accommodation, safety, and event delivery checks.
4. **Comparative criteria:** carbon, multimodal connectivity, readiness/upgrades, costs, climate resilience, fan access, sustainability, and social/human-rights risk.
5. **Sensitivity and Pareto results:** show whether the preferred bid changes under alternative weights or uncertain inputs.

OSM/Overpass is suitable for finding candidate facilities and coordinates, not for certifying seating capacity, VIP/hospitality facilities, pitch readiness, or competition compliance. OurAirports helps with airport discovery but does not provide complete current passenger capacity or scheduled service. OpenRailwayMap/OSM describes network infrastructure, not necessarily passenger service. Require primary venue/airport/rail sources or keep an explicit lower-confidence status. Expandable seating and embodied-carbon estimates need an engineering/cost scenario and must not be displayed as confirmed upgrades. Airport category and 90-minute-radius checks are user-defined screening policies unless an applicable event requirement explicitly sets them; do not label them FIFA rules without that source.

## 8. Proposed code structure

Keep the existing medallion components where they fit; add bounded modules rather than a second standalone pipeline:

```text
src/
  contracts/          # schemas, canonical IDs, units, requirements registry
  extract/            # FIFA, historical matches, airports, factors, transit
  transform/          # match/venue/team normalization, network edges
  emissions/          # team legs, spectator scenarios, factor application
  demand/             # origin/mode scenarios; ML only with validated labels
  optimization/       # schedule auditor, cost matrices, CP-SAT solver, bounds
  services/           # national architect and bid comparison
app/
  streamlit_app.py
tests/
  unit/               # per-module contract, calculation, and constraint tests
  integration/        # medallion and end-to-end workflow tests
```

Use configuration for source versions, factor policy, event format, solver time, and objective weights. Do not create output directories or write files at module import. Keep paths relative to the configured project root.

## 9. Phased implementation and validation

1. **Reconcile 2026 schedule snapshots and define schemas.** Map the local blank-location CSV to official match IDs and venue allocations; preserve pre-event, actual, and proposed versions separately. Add data-contract tests for completeness, unique IDs, bracket slots, and source status.
2. **Add source registry and Bronze adapters.** Connect the Collection package and versioned official sources to the pipeline. Add one focused ingestion test module per adapter; check row/column contracts and provenance.
3. **Build Silver canonical entities and transport edges.** Add team/nation crosswalks, event-specific venue records, route evidence, and missing-data handling. Test aliases, coordinates, geodesics, airport joins, and network-distance labels.
4. **Implement deterministic emissions and fan scenarios.** Test units, factor vintage, Qatar/shared-airport routing, inbound/return legs, attendance accounting, and uncertainty propagation.
5. **Rework CP-SAT around declared constraints and carbon costs.** Use hand-checkable toy cases for venue assignment, 48/72-hour booking buffers, capacity, city balance, rest, bracket scenarios, and feasible/optimal status reporting.
6. **Build Mode A, the Schedule Suitability Auditor / Expectation Meter.** Implement the 0–100 score against a named feasible reference, report submitted/reference/best-found schedules and solver bounds, preserve per-team increases as well as reductions, and recommend only legal swaps. Include team and spectator components, confidence ranges, and clear “not scoreable” states.
7. **Build Mode B, the Carbon-Aware Auto-Planner / National Tournament Architect.** Accept host country or user-specified coalition, teams, `K`, and a tournament template; discover and screen candidate venues/airports; form candidate hubs; use team and supporter origin-affinity evidence or labeled scenarios; and return assignments, route coverage, rest/booking checks, city fairness, maps, and CSV outputs.
8. **Add the Global Bid Feasibility & Country Ranker and integrate the workflows.** Compare a named candidate set using evidence quality, event-specific gates, component metrics, and Pareto/sensitivity results. Add schedule upload and scenario controls to Streamlit, plus maps, CSV export, and a source/assumption panel. Keep rank order optional when user weights or evidence do not justify one. Keep the existing pipeline available until the new path passes full regression.

For each new module, run `ruff format` on its files, `ruff check` on its source and tests, and the matching focused `pytest` module. After each vertical slice, run the existing reference tests and the new integration tests. Add Ruff and OR-Tools to the maintained project/development configuration when their corresponding work begins.

## 10. Decisions to lock before implementation

- Which schedule is the Mode A preset: the original 2026 pre-event allocation, actual played allocation, or both?
- Which tournament templates and candidate host territories are in the first release?
- What minimum transit/flight evidence is acceptable before an itinerary is considered feasible?
- Which emissions scopes are included in the headline score, and which remain separate context metrics?
- What city-load and team-travel fairness limits are hard constraints versus user-adjustable preferences?
- Who reviews and updates the FIFA requirements registry for each event/version?
