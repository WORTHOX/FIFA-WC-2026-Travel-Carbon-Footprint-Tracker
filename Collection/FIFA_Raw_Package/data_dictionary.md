# FIFA Raw Data Package — Data Dictionary

## 1. Domain `01_Tournament_Matches`

### `matches_YYYY.csv` (2006, 2010, 2014, 2018, 2022)
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `key_id` | Integer | Unique match record surrogate key | No | `760` |
| `tournament_id` | String | FIFA tournament identifier | No | `WC-2006` |
| `tournament_name` | String | Formal tournament edition title | No | `2006 FIFA Men's World Cup` |
| `match_id` | String | Unique match identifier | No | `M-2006-01` |
| `match_name` | String | Match fixture title (Team 1 vs Team 2) | No | `Germany vs Costa Rica` |
| `stage_name` | String | Tournament competition stage | No | `group stage` |
| `group_name` | String | Group designation (if group stage) | Yes | `Group A` |
| `group_stage` | Integer | Binary flag: 1 if group stage, 0 if knockout | No | `1` |
| `knockout_stage` | Integer | Binary flag: 1 if knockout stage, 0 if group | No | `0` |
| `match_date` | Date | Calendar date of match (YYYY-MM-DD) | No | `2006-06-09` |
| `match_time` | Time | Local kickoff time (HH:MM:SS) | Yes | `18:00:00` |
| `stadium_name` | String | Name of match venue stadium | No | `FIFA World Cup Stadium, Munich` |
| `city_name` | String | Host city name | No | `Munich` |
| `country_name` | String | Host nation | No | `Germany` |
| `home_team_name` | String | Official name of home / first-listed team | No | `Germany` |
| `home_team_code` | String | FIFA 3-letter country code | No | `GER` |
| `away_team_name` | String | Official name of away / second-listed team | No | `Costa Rica` |
| `away_team_code` | String | FIFA 3-letter country code | No | `CRC` |
| `score` | String | Full-time match score string | No | `4-2` |
| `home_team_score` | Integer | Regular + extra time goals scored by home team | No | `4` |
| `away_team_score` | Integer | Regular + extra time goals scored by away team | No | `2` |
| `extra_time` | Integer | Binary flag: 1 if match went to extra time | No | `0` |
| `penalty_shootout` | Integer | Binary flag: 1 if decided by penalty shootout | No | `0` |
| `result` | String | Match outcome label | No | `home team win` |

### `d5_001_porto_alegre_discrepancy_crosswalk.csv`
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `discrepancy_id` | String | Discrepancy identifier | No | `D5_001` |
| `match_date` | Date | Match date | No | `2014-06-18` |
| `match` | String | Match fixture title | No | `Australia vs Netherlands` |
| `erroneous_source` | String | Source containing invalid venue | No | `results.csv (Row 37891)` |
| `erroneous_venue_claim` | String | Erroneous venue recorded | No | `Curitiba` |
| `official_ground_truth_venue` | String | Verified ground truth venue | No | `Estadio Beira-Rio, Porto Alegre, Brazil` |
| `official_attendance` | Integer | Official turnstile attendance | No | `42877` |
| `audit_resolution` | String | Resolution disposition | No | `Confirmed Estadio Beira-Rio, Porto Alegre` |

---

## 2. Domain `02_Stadiums`

### `wc2026_stadium_metadata_verified.csv`
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `stadium_id` | String | Unique venue code | No | `STAD-01` |
| `official_fifa_name` | String | Tournament official clean-venue label | No | `BC Place` |
| `commercial_name` | String | Commercial corporate naming-rights name | No | `BC Place` |
| `city` | String | FIFA Host City / Community designation | No | `Vancouver` |
| `country` | String | Host Country | No | `Canada` |
| `state_province` | String | State or Province code | No | `BC` |
| `local_municipality` | String | Specific physical municipal jurisdiction | No | `Vancouver, BC` |
| `latitude` | Float | Geographic latitude (WGS84) | No | `49.2767` |
| `longitude` | Float | Geographic longitude (WGS84) | No | `-123.1119` |
| `permanent_capacity` | Integer | Permanent architectural seating capacity | No | `54500` |
| `tournament_operational_capacity` | Integer | FIFA World Cup 2026 tournament capacity | No | `54000` |

---

## 3. Domain `03_Airports`

### `host_city_airport_mapping.csv`
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `host_city` | String | FIFA tournament host city | No | `Vancouver` |
| `host_country` | String | Host nation | No | `Canada` |
| `airport_role` | String | Designation: PRIMARY or SECONDARY | No | `PRIMARY` |
| `iata_code` | String | 3-letter IATA airport code | No | `YVR` |
| `icao_code` | String | 4-letter ICAO airport code | No | `CYVR` |
| `airport_name` | String | Official commercial airport name | No | `Vancouver International Airport` |
| `latitude` | Float | Geographic latitude | No | `49.1939` |
| `longitude` | Float | Geographic longitude | No | `-123.1844` |

---

## 4. Domain `05_Team_Travel`

### `team_base_camps_2026_official.csv`
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `participating_member_association` | String | Exact FIFA official member association label | No | `Spain` |
| `normalized_display_name` | String | Unicode display-normalized country name | No | `Spain` |
| `host_country` | String | Host nation of team base camp | No | `United States` |
| `fifa_city_community` | String | Official FIFA host city / community | No | `Chattanooga` |
| `fifa_training_site` | String | Official FIFA training site designation | No | `Baylor School` |
| `physical_facility_name` | String | Verified physical facility name | No | `Baylor School` |
| `local_municipality` | String | Verified local municipal jurisdiction | No | `Chattanooga, TN` |
| `campus_address` | String | Street-level physical address | Yes | `171 Baylor School Rd, Chattanooga, TN 37405` |
| `primary_allocation_status` | String | Verification status: FIFA primary source | No | `VERIFIED` |
| `secondary_allocation_status` | String | Independent secondary verification | No | `NOT_FOUND_IN_AUDIT` |
| `facility_identity_status` | String | Verification of physical facility name | No | `VERIFIED` |
| `municipality_status` | String | Verification of municipal jurisdiction | No | `VERIFIED` |
| `street_address_status` | String | Verification of street address | No | `VERIFIED` |
| `training_infrastructure_status` | String | Verification of pitch technical data | No | `VERIFIED` |
| `naming_equivalence_status` | String | EXACT_NAME_MATCH / ALIAS_VERIFIED / UNVERIFIED | No | `EXACT_NAME_MATCH` |

---

## 5. Domain `08_Emission_Factors`

### `desnz_2025_passenger_transport_factors.csv`
| Column Name | Data Type | Description | Nullable | Example Value |
| :--- | :--- | :--- | :---: | :--- |
| `activity_id` | String | Identifier of transport activity | No | `DESNZ-AIR-DOM` |
| `category` | String | Transport mode category (Air, Rail, Bus) | No | `Domestic Flights` |
| `unit_basis` | String | Emission measurement basis | No | `kg CO2e per passenger-km` |
| `co2e_factor` | Float | Total GHG conversion factor (CO2, CH4, N2O) | No | `0.2458` |
| `co2_factor` | Float | Carbon dioxide component factor | No | `0.2421` |
| `ch4_factor` | Float | Methane component factor | No | `0.0001` |
| `n2o_factor` | Float | Nitrous oxide component factor | No | `0.0036` |
| `radiative_forcing_included` | String | Binary flag / status on radiative forcing | No | `YES` |
