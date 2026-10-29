# FIFA World Cup 2026: Oral Defense & Viva Preparation Guide
### Project Title: FIFA World Cup 2026 Travel & Carbon Footprint Tracker
**Program:** M.Tech AIML (2026–2028) | **Team 4 (PID-4):** Prisha Kumar, Aryan Dalvi, Sumit Prasad, Atharva Baikar  
**Project Guides:** Prof. Anjali Dalvi & Prof. Pooja Kamat  
**Tone & Style:** Easy, clear, conversational English with real-world examples for viva defense.

---

## 1. Quick 30-Second & 60-Second Elevator Pitch

### The 30-Second Version (To open the presentation or give a quick summary)
> *"Good morning Professors. Our project tracks and reduces the environmental impact of the upcoming FIFA World Cup 2026. This tournament will be the biggest in history—with 48 teams, 104 matches, and 16 host cities across the US, Canada, and Mexico. Because all 16 stadiums are already built, 88% of the tournament's 7.8 million ton carbon footprint comes from flights and travel. We built a fast data engineering pipeline using DuckDB and Parquet to calculate travel emissions, perform statistical analysis, and simulate smarter travel routes that can cut carbon emissions by up to 14.7%."*

### The 60-Second Version (When asked: "Explain your project and team roles")
> *"Professors, the FIFA World Cup 2026 is geographically massive, spanning over 5,000 kilometers from Vancouver to Mexico City. Unlike Qatar 2022 where all stadiums were in one single city, in 2026 teams and 6 million fans must fly between matches.  
Our team built an end-to-end data pipeline. Aryan designed the Medallion Lakehouse architecture using DuckDB and Apache Parquet. Prisha developed the scenario simulations to evaluate regional travel hubs. Sumit leads the Exploratory Data Analysis and statistical testing to detect unfair team travel burdens. Atharva built the Power BI and Streamlit dashboards for organizers to test different travel schedules.  
Together, our tool gives sports organizers and fans a practical way to measure emissions before the tournament starts and take action to reduce them."*

---

## 2. Essential Numbers to Memorize (Cheat Sheet)

| Parameter | Exact Value | Plain English Explanation |
| :--- | :--- | :--- |
| **Number of Teams** | **48 teams** | Expanded from 32 teams in 2022 (50% more teams). |
| **Total Matches** | **104 matches** | Up from 64 matches in 2022 (40 more games). |
| **Host Cities & Countries** | **16 cities, 3 countries** | 11 in USA, 3 in Mexico, 2 in Canada (~5,000 km span). |
| **Total Carbon Footprint** | **7.77 to 7.80 Mt CO₂e** | Estimated total emissions (Megatonnes of CO₂ equivalent). |
| **Travel Share of Emissions** | **~87.8% (~6.8 Mt)** | Flights and ground transport for fans and teams. |
| **Stadium Operations Share** | **~3.1% (~238,000 t)** | Power, lighting, and cooling for matches. |
| **Spectator Attendances** | **6.0 Million** | Total ticketed attendances across all 104 matches. |
| **Team Flights Share** | **~0.2% (~17,700 t)** | Private charter flights for the 48 team squads. |
| **Regional Clustering Savings** | **−14.7% (−1.14 Mt)** | Savings if fans and teams stay in one regional zone. |
| **Rail Shift Savings** | **−0.45% (−35,000 t)** | Very small savings because North America lacks high-speed trains. |
| **Earth Radius ($R$)** | **6,371 km** | Radius used in the Haversine distance formula. |
| **Flight Detour Uplift** | **+5% to +8%** | Extra distance planes fly to avoid weather and traffic. |
| **Radiative Forcing Multiplier** | **~1.9× (DEFRA)** | Multiplier for high-altitude greenhouse warming from jets. |
| **DuckDB Query Speed** | **< 15 milliseconds** | Instant in-memory query time for dashboard filters. |

---

## 3. Project Overview & Background (Q1 – Q4)

### Q1: Why choose FIFA World Cup 2026? How is it different from Qatar 2022 or Russia 2018?
- **Quick 1-Line Answer:** Qatar was tiny and compact within one city, but 2026 spans an entire continent where flying is the only option.
- **Detailed Explanation:**  
  In Qatar 2022, all 8 stadiums were located within a 55-kilometer radius around Doha. Teams stayed in one hotel, and fans took the metro to matches. In 2026, the tournament has 48 teams playing across 16 cities in Canada, Mexico, and the USA—spanning over 5,000 kilometers. Teams and fans cannot take the metro from Mexico City to Vancouver; they have to fly.
- **Real-Life Example:** In Qatar, a fan could watch an afternoon match and an evening match on the same day by riding the subway. In 2026, traveling between two consecutive games can mean a 6-hour flight across 3 time zones.
- **Keywords to mention:** 5,000 km geographic span, 3 countries, 16 cities, continent-wide aviation.

---

### Q2: Explain the "Infrastructure vs. Aviation Paradox" mentioned on Slide 3.
- **Quick 1-Line Answer:** Stadiums produce very little emissions because they are already built, but travel produces almost all the emissions because cities are far apart.
- **Detailed Explanation:**  
  In previous World Cups (like Qatar 2022 or Brazil 2014), building brand new air-conditioned stadiums produced huge amounts of carbon. But for 2026, all 16 stadiums in the US, Canada, and Mexico already exist (mostly NFL and soccer stadiums). Therefore, stadium operations account for only **3.1% (~238,000 tons)** of emissions. On the other hand, because the host cities are so far apart, travel produces **87.8% (~6.8 million tons)**.  
  The paradox is: *Even though we are building zero new stadiums, 2026 will have the highest carbon footprint in history because of flying.*
- **Real-Life Example:** It is like saving money by not buying a new car, but spending a fortune on airplane tickets because your office is on another continent.
- **Keywords to mention:** Reused infrastructure, 3.1% stadiums vs 87.8% travel, 6.8 million tons travel emissions.

---

### Q3: Why build a pre-event tracker if FIFA already publishes sustainability reports?
- **Quick 1-Line Answer:** FIFA's reports come out *after* the tournament when the pollution has already happened; our tool helps plan and reduce emissions *before* people travel.
- **Detailed Explanation:**  
  FIFA and the UN publish "post-event" reports 1 to 2 years after the tournament finishes. By then, the damage is done. Our tool is a "pre-event" simulation tracker. It allows tournament organizers, team managers, and fans to test different scheduling options and make greener travel choices *before* booking tickets.
- **Real-Life Example:** A post-event report is like looking at your hospital bill after you get sick. A pre-event tracker is like eating healthy food so you don't get sick in the first place.
- **Keywords to mention:** Pre-event vs. post-event, proactive scheduling, actionable intervention.

---

### Q4: How does this project support the United Nations Sustainable Development Goals (SDGs)?
- **Quick 1-Line Answer:** It directly supports SDG 13 (Climate Action) and SDG 12 (Responsible Consumption).
- **Detailed Explanation:**  
  - **SDG 13 (Climate Action):** By calculating exact travel emissions and modeling regional cluster schedules, we help sports organizations reduce aviation pollution.
  - **SDG 12 (Responsible Consumption & Production):** By promoting ground rail travel and direct routes, we help prevent wasteful charter flights and unnecessary travel miles.

---

## 4. Problem Statement & Carbon Emissions (Q5 – Q8)

### Q5: Why are team flights only ~0.2% of emissions while fan travel is ~87.8%?
- **Quick 1-Line Answer:** It is simply the difference between 3,000 team members versus 6 million traveling fans.
- **Detailed Explanation:**  
  There are only 48 teams. Each team squad has about 50 to 70 people (players, coaches, medical staff). That is roughly 3,000 people flying on private charter flights. Even though charter flights produce more emissions per person, the total volume is small (~17,700 tons, or 0.2%). In contrast, there are **6.0 million ticket-holding spectators** flying commercial airlines and driving cars from all over the world, producing **6.8 million tons (87.8%)**.
- **Real-Life Example:** Imagine 1 team bus driving to a stadium versus 50,000 spectators driving separate cars to the same match. The spectator cars will always cause vastly more pollution than the single team bus.
- **Keywords to mention:** 3,000 squad members vs. 6 million fan attendances, volume effect.

---

### Q6: What are your 4 data sources and how did you verify them?
- **Quick 1-Line Answer:** We use the official FIFA schedule, stadium coordinates, government emission factors, and aviation flight tables.
- **Detailed Explanation:**  
  1. **FIFA Official Match Schedule:** Contains match IDs, dates, team pairings, and host stadium names for all 104 matches.
  2. **Host City & Stadium Geo-Coordinates:** OpenStreetMap and stadium databases providing exact latitude and longitude for each venue.
  3. **UK DESNZ (DEFRA) & US EPA Emission Factors:** Official government conversion tables telling us how many grams of CO₂e are produced per passenger-kilometer.
  4. **Aviation Datasets (ICAO & OpenFlights):** Real-world flight routing data, airport codes (IATA/ICAO), and detour rates.
- **Keywords to mention:** FIFA schedule, Geo-coordinates, DEFRA/EPA factors, ICAO flight benchmarks.

---

### Q7: What is entity resolution and how did you solve it across datasets?
- **Quick 1-Line Answer:** Entity resolution means matching different names that refer to the exact same stadium or city across different files.
- **Detailed Explanation:**  
  In one dataset, a venue is called *"MetLife Stadium"*. In the FIFA schedule, it is written as *"New York/New Jersey Stadium"*. In a city database, it is listed as *"East Rutherford, NJ"*. If you do a simple database join, it fails. We solved this by building a clean lookup table where each stadium has one unique ID (`venue_id`), standard name, and fixed GPS coordinates.
- **Real-Life Example:** It is like your friend having a nickname, an official name on his passport, and a username on Instagram. You need a phonebook that maps all three names to the same person.
- **Keywords to mention:** MetLife vs. NY/NJ, `venue_id`, master lookup mapping.

---

### Q8: Why are you using both UK DEFRA and US EPA emission factors? What is the difference?
- **Quick 1-Line Answer:** US EPA gives standard domestic emissions, while UK DEFRA includes the extra high-altitude warming effect called Radiative Forcing.
- **Detailed Explanation:**  
  When an airplane flies at 35,000 feet, it emits not just CO₂, but also water vapor contrails and nitrogen oxides that trap heat. UK DEFRA applies a **Radiative Forcing multiplier (~1.9×)** to account for this extra high-altitude warming effect. US EPA does not always include radiative forcing. By using DEFRA for flights and EPA for US domestic ground vehicles, our carbon calculations are scientifically accurate and globally accepted.
- **Real-Life Example:** Walking in the sun warms you up, but walking in the sun while wearing a black plastic jacket warms you up twice as fast. Radiative forcing is that extra heat-trapping blanket in the upper atmosphere.
- **Keywords to mention:** Radiative Forcing (~1.9×), high-altitude contrails, DEFRA for aviation, EPA for ground.

---

## 5. Data Pipeline & Medallion Architecture (Q9 – Q12)

### Q9: What data quality checks do you perform during data ingestion?
- **Quick 1-Line Answer:** We check for missing values, valid GPS ranges, logical match dates, and duplicate records.
- **Detailed Explanation:**  
  Before raw data is accepted into the pipeline, we run four automatic validation checks:  
  1. **Null Checks:** Ensure no match has an empty date, missing team, or blank venue.  
  2. **Range Checks:** Latitude must be between -90° and +90°; longitude between -180° and +180°.  
  3. **Temporal Logic:** Knockout matches must occur *after* group stage matches, never before.  
  4. **Uniqueness:** Match IDs must be unique (exactly 104 distinct matches).
- **Keywords to mention:** Great Expectations / Pydantic, schema enforcement, temporal logic.

---

### Q10: Explain the Medallion Architecture (Bronze → Silver → Gold).
- **Quick 1-Line Answer:** Bronze stores raw files as received, Silver cleans and formats them, and Gold prepares the final analysis tables.
- **Detailed Explanation:**  
  - **Bronze Layer (Raw):** Stores unmodified CSV and JSON files exactly as downloaded from FIFA and open data portals. It acts as our permanent raw backup.  
  - **Silver Layer (Cleaned):** Cleans column names, fixes date formats, removes nulls, and links stadiums to teams using `venue_id`.  
  - **Gold Layer (Analytics):** Stores our final Star Schema table (`FactTravelLeg.parquet`) with pre-calculated distances and carbon emissions, ready for Power BI and Streamlit.
- **Real-Life Example:** Think of preparing food in a restaurant.  
  - *Bronze:* Raw vegetables from the market with dirt on them.  
  - *Silver:* Washed, peeled, and chopped vegetables in clean bowls.  
  - *Gold:* The cooked, delicious dish ready to serve on the customer's table.
- **Keywords to mention:** Bronze (raw), Silver (cleansed/standardized), Gold (business-ready star schema).

---

### Q11: Why use Medallion Architecture instead of writing everything in a single Python script?
- **Quick 1-Line Answer:** It makes debugging simple, prevents data corruption, and ensures reproducible research.
- **Detailed Explanation:**  
  If you write everything in one big script and an error happens at the very end, you have to rerun the entire script from scratch. In a Medallion architecture, each layer is isolated. If our dashboard formula needs a change, we only update the Gold layer without re-downloading or re-cleaning the raw Bronze data.
- **Keywords to mention:** Modularity, error isolation, reproducibility, clean lineage.

---

### Q12: Why choose DuckDB and Apache Parquet over traditional MySQL or PostgreSQL?
- **Quick 1-Line Answer:** DuckDB runs inside Python with zero server setup and queries columnar Parquet files up to 10 times faster than relational databases.
- **Detailed Explanation:**  
  1. **Zero Configuration:** PostgreSQL requires installing a database server, setting up user passwords, managing ports, and network overhead. DuckDB runs directly inside Python like SQLite (`import duckdb`).  
  2. **Columnar Processing:** PostgreSQL reads data row by row, which is slow for calculating sums and averages across millions of records. DuckDB reads only the columns you need, making aggregation queries take less than 15 milliseconds.  
  3. **Parquet Compression:** Parquet files compress data by 70% to 80% compared to CSV files, saving disk space and memory.
- **Real-Life Example:** Row-based databases are like reading an entire book page by page just to find the total word count. Columnar DuckDB goes straight to the index page and gets the number instantly.
- **Keywords to mention:** Embedded OLAP, zero-copy, columnar storage, 70% compression.

---

## 6. Pipeline Logic & The Critical "PySpark Trap" (Q13 – Q16)

### Q13: How does the SQL `LAG()` function track a team's flight route?
- **Quick 1-Line Answer:** `LAG()` looks at the previous row to find where the team played their last game, giving us their departure city.
- **Detailed Explanation:**  
  A flight happens between where a team played *Match N-1* (departure) and where they play *Match N* (arrival). In SQL, `LAG(venue_id)` looks at the preceding row for the same team.  
  ```sql
  SELECT 
      team_id,
      match_id,
      LAG(venue_id) OVER (PARTITION BY team_id ORDER BY match_date) AS departure_venue,
      venue_id AS arrival_venue,
      match_date
  FROM silver_matches;
  ```
  Once we have both the departure and arrival venue IDs on the same row, we join their GPS coordinates and calculate the Haversine distance.
- **Real-Life Example:** If Argentina plays Game 1 in Miami on June 12 and Game 2 in Dallas on June 18, `LAG()` pulls Miami into Game 2's row so the computer knows Argentina must travel from Miami to Dallas.
- **Keywords to mention:** `LAG() OVER (PARTITION BY team_id ORDER BY match_date)`, origin-destination pairing.

---

### Q14: Explain your Gold Star Schema (`FactTravelLeg`).
- **Quick 1-Line Answer:** It has one central fact table with numbers (distances and emissions) connected to three dimension tables with descriptions (teams, venues, dates).
- **Detailed Explanation:**  
  - **Fact Table (`FactTravelLeg`):** Each row represents one travel leg. It stores numbers like `distance_km`, `travel_mode`, `passengers`, and `co2e_kg`.  
  - **Dimension Tables:**  
    - `DimTeam`: Team name, confederation (UEFA, CONMEBOL, etc.), seeded rank.  
    - `DimVenue`: Stadium name, city, country, capacity, latitude, longitude.  
    - `DimDate`: Match date, stage (Group, Round of 32, Final), rest days since last match.
- **Real-Life Example:** The Fact table is your shopping receipt listing total amounts and quantities. The Dimension tables are the store directory explaining what item was bought, who bought it, and which store branch it was at.
- **Keywords to mention:** Star schema, Ralph Kimball, fact vs. dimension, foreign keys.

---

### Q15: What does "Idempotent Pipeline" mean and how do you ensure it?
- **Quick 1-Line Answer:** It means running the pipeline multiple times always produces the exact same clean result without creating duplicate records.
- **Detailed Explanation:**  
  If our script crashes halfway through and we run it again, an idempotent pipeline will overwrite or recreate the tables cleanly instead of appending duplicate rows. We achieve this by using `CREATE OR REPLACE TABLE` statements in DuckDB and organizing tasks in a `Makefile`.
- **Keywords to mention:** Deterministic outputs, overwrite vs. append, Makefile automation.

---

### Q16: CRITICAL TRAP QUESTION: You only have 104 matches and 48 teams. Isn't PySpark total overkill? Why not just use Pandas?
- **Quick 1-Line Answer:** Pandas is fine for 104 matches, but PySpark is needed to simulate 6.0 million spectator fans and 67,600 alternative schedule combinations without running out of memory.
- **Detailed Explanation (Answer with confidence):**  
  *"Sir/Ma'am, that is an excellent question. For simply analyzing the 104 team matches, Pandas and DuckDB are indeed completely sufficient.  
  However, our project has two heavy components in Week 6:  
  1. **6.0 Million Spectator Simulations:** We simulate millions of fan journeys traveling by domestic air, international flights, and cars.  
  2. **Combinatorial Schedule Permutations:** To test if FIFA could have designed a better schedule, we evaluate **67,600 possible group-stage arrangements**.  
  Running millions of probabilistic rows in Pandas causes memory crashes on a standard laptop. PySpark distributes these calculations across all CPU cores, allowing the simulations to complete in minutes without running out of RAM."*
- **Real-Life Example:** A motorcycle is enough to carry one person (104 team matches), but you need a cargo truck when moving 6 million people's luggage (spectator Monte Carlo simulation).
- **Keywords to mention:** 6 million spectator trips, 67,600 schedule permutations, multi-core distributed processing, preventing RAM crashes.

---

## 7. Mathematical Formulas & Scenario Modeling (Q17 – Q20)

### Q17: Write and explain the Haversine formula on the whiteboard. Why not Euclidean distance?
- **Quick 1-Line Answer:** Haversine calculates distance on a curved 3D globe using latitude and longitude; Euclidean distance assumes the Earth is completely flat.
- **Detailed Explanation & Formula:**  
  The formula is:
  $$a = \sin^2\left(\frac{\Delta \phi}{2}\right) + \cos(\phi_1) \cdot \cos(\phi_2) \cdot \sin^2\left(\frac{\Delta \lambda}{2}\right)$$
  $$d = 2R \cdot \arcsin(\sqrt{a})$$
  Where:
  - $\phi_1, \phi_2$ = latitudes in radians ($\Delta \phi = \phi_2 - \phi_1$)
  - $\lambda_1, \lambda_2$ = longitudes in radians ($\Delta \lambda = \lambda_2 - \lambda_1$)
  - $R = 6,371\text{ km}$ = mean radius of the Earth.
  
  **Why not Euclidean distance ($d = \sqrt{\Delta x^2 + \Delta y^2}$)?**  
  Euclidean distance treats coordinates as points on a flat piece of paper. Over continental distances (like Mexico City to Vancouver ~4,000 km), flat-plane calculations are wrong by 30% to 40% because Earth curves in 3D space.
- **Real-Life Example:** If you stretch a flat piece of tape across an orange, it wrinkles and gives the wrong length. You must measure along the curved peel of the orange.
- **Keywords to mention:** Great-circle distance, spherical trigonometry, $R = 6,371\text{ km}$, 30–40% curvature distortion.

---

### Q18: What are the real-world limitations of Haversine for aviation?
- **Quick 1-Line Answer:** Airplanes cannot fly in a perfect straight line because of wind, weather storms, and air traffic control.
- **Detailed Explanation:**  
  Haversine gives the theoretical shortest path between two points (a great-circle line). But in real life, commercial and charter flights face weather, jet streams, closed airspace, and holding patterns while waiting to land. To make our numbers realistic, we add the official ICAO **detour uplift factor of +5% to +8%** to all Haversine flight distances.
- **Keywords to mention:** ICAO detour uplift (+5% to +8%), holding patterns, flight corridors.

---

### Q19: How do you model the 6.0 million spectator fans?
- **Quick 1-Line Answer:** We break the 6 million fans into 3 realistic travel categories based on where they come from and how they travel.
- **Detailed Explanation:**  
  1. **International Air (35% of fans):** Fans flying into North America from Europe, South America, Asia, etc. They produce the most emissions (~4.77 Mt) because their average round trip is ~19,400 km.  
  2. **Domestic Air (52% of fans):** Fans living in North America flying between distant host cities (average round trip ~4,733 km, producing ~1.73 Mt).  
  3. **Domestic Road (13% of fans):** Local fans who drive personal cars or buses to nearby stadiums (average round trip ~400 km, producing only ~0.035 Mt).
- **Keywords to mention:** 35% international air, 52% domestic air, 13% domestic drive.

---

### Q20: Explain your 3 scenarios. Why did Regional Clustering save 14.7% while Rail Shift saved only 0.45%?
- **Quick 1-Line Answer:** Regional clustering eliminates thousands of long cross-country flights, whereas rail shift is tiny because North America lacks high-speed trains.
- **Detailed Explanation:**  
  - **Scenario 1: Baseline (Official FIFA Schedule):** Teams and fans travel across the continent as currently scheduled (~7.80 Mt total emissions).  
  - **Scenario 2: Regional Hub Clustering (Saves −14.7% / −1.14 Mt):** Teams play all three group matches within one region (e.g., East: Boston, New York, Philadelphia). This eliminates cross-country flights from Miami to Seattle.  
  - **Scenario 3: Ground Rail Shift (Saves only −0.45% / −35,000 t):** Shifting flights under 500 km to passenger trains. It produces almost no savings because less than 3% of all match city pairs in North America are under 500 km. Most cities are 1,000 to 4,000 km apart.
- **Real-Life Example:** In Europe, you can take a fast train between Paris, Brussels, and Amsterdam. But you cannot take a 2-hour train from Dallas to Seattle; you have to fly for 5 hours.
- **Keywords to mention:** Regional clustering (−14.7%), Rail shift (−0.45%), lack of North American rail network.

---

## 8. Exploratory Data Analysis (EDA) — Sumit Prasad's Core Role (Q21 – Q23)

### Q21 (Directly for Sumit): What is your specific role in this project, and what are the 6 main EDA questions?
- **Quick 1-Line Answer:** I lead the Exploratory Data Analysis and Statistical Validation, analyzing team travel fairness and schedule burdens across 6 core questions.
- **Detailed Explanation:**  
  *"Professors, my responsibility is to validate the data statistically and answer 6 critical questions:*  
  1. **Total & Average Distance:** What is the total and average travel distance per team?  
  2. **Burden Distribution:** Which specific teams travel the most and the least?  
  3. **Group Fairness:** Did FIFA distribute travel distances fairly across all 12 groups (A to L)?  
  4. **Host City Traffic:** Which stadiums and airports handle the heaviest travel loads?  
  5. **Rest-Day Penalties:** Do teams with long flights get enough rest days to recover?  
  6. **Stage Comparison:** What percentage of total emissions occurs in the group stage versus the knockout rounds?"*
- **Keywords to mention:** 6 EDA questions, group fairness, rest-day penalties, stage breakdown.

---

### Q22 (Directly for Sumit): What statistical distribution do you expect for travel distance, and what tests will you run?
- **Quick 1-Line Answer:** We expect a right-skewed distribution, so we will use the Shapiro-Wilk test to confirm non-normality, and use median, IQR, and the Kruskal-Wallis test.
- **Detailed Explanation:**  
  *"We do not expect travel distances to form a symmetrical bell curve. It will be **right-skewed (positively skewed)**.  
  Why? Because most of the 48 teams will only play 3 group matches and travel moderate distances (3,000 to 6,000 km). However, the few top teams that reach the semi-finals and final will play up to 8 matches and travel over 12,000 km.  
  To test this formally:  
  1. I will run the **Shapiro-Wilk test**. If the p-value is less than 0.05, it proves the data is not normally distributed.  
  2. Because the data is non-normal, we cannot use standard mean or standard deviation. Instead, we must report the **median and IQR (Interquartile Range)**.  
  3. To check if groups are balanced fairly, we cannot use ANOVA. We will use the non-parametric **Kruskal-Wallis H-test**."*
- **Real-Life Example:** Think of people's salaries in a company. Most people earn an average salary, but the CEO earns millions, pulling the average up. The median gives a much fairer picture than the mean.
- **Keywords to mention:** Right-skewed distribution, Shapiro-Wilk test ($p < 0.05$), Median & IQR, Kruskal-Wallis test instead of ANOVA.

---

### Q23 (Directly for Sumit): How do you mathematically define and detect "travel burden outliers"?
- **Quick 1-Line Answer:** We detect outliers using Tukey's IQR fences and calculate a Rest-Day Burden Ratio.
- **Detailed Explanation:**  
  *"I use two clear mathematical rules to detect unfair schedules:  
  1. **Tukey's Fences (Non-parametric Outlier Rule):**  
     $$\text{Upper Outlier Fence} = Q_3 + 1.5 \times \text{IQR}$$  
     Any team whose cumulative travel distance exceeds this fence is flagged as an outlier suffering an excessive travel burden.  
  2. **Rest-Day Burden Ratio:**  
     $$\text{Burden Ratio} = \frac{\text{Distance Flown (km)}}{\text{Rest Days Between Matches}}$$  
     Flying 3,000 km with 6 rest days is manageable. But flying 3,000 km with only 2 rest days creates severe physical exhaustion and jet lag. Teams in the worst 5% of this ratio are highlighted in our dashboard as scheduling anomalies."*
- **Real-Life Example:** Running 10 kilometers with 3 days of rest is easy. Running 10 kilometers with only 4 hours of sleep is exhausting. The ratio between effort and rest is what really matters.
- **Keywords to mention:** Tukey's fences ($Q_3 + 1.5 \times \text{IQR}$), Rest-Day Burden Ratio, top 5th percentile anomalies.

---

## 9. Power BI Dashboard & Streamlit App (Q24 – Q26)

### Q24: What are the 3 pages of your Power BI dashboard and what does each show?
- **Quick 1-Line Answer:** Page 1 gives the overall carbon footprint, Page 2 shows team-by-team travel fairness, and Page 3 allows side-by-side scenario comparisons.
- **Detailed Explanation:**  
  - **Page 1: Executive Overview:** High-level KPI cards (Total Carbon in Mt, Average Distance per Team, Flights vs. Road percentage split, and host city map).  
  - **Page 2: Team Burden Analysis:** Bar charts of total travel distance per team, outlier alerts (highlighting teams beyond Tukey's fence), and rest-day heatmaps.  
  - **Page 3: What-If Scenario Comparison:** Side-by-side interactive comparison showing baseline carbon versus Regional Hub Clustering and Rail Shift savings.
- **Keywords to mention:** 3 pages, Executive Overview, Team Burden, Scenario Comparison.

---

### Q25: Why are you using both Power BI and Streamlit? Why not just one?
- **Quick 1-Line Answer:** Power BI is built for executive reporting, while Streamlit is an interactive web app where users can drag sliders to run live simulations.
- **Detailed Explanation:**  
  - **Power BI:** Excellent for executive presentations, polished charts, and filtering by team or confederation.  
  - **Streamlit:** An open-source Python web app. It lets a user interactively drag sliders (e.g., *"What if 20% of fans take trains?"* or *"What if Group E plays only in California?"*) and instantly computes the new carbon footprint in Python in under 15 milliseconds.
- **Keywords to mention:** Power BI for reporting, Streamlit for interactive slider simulations.

---

### Q26: How does DuckDB connect to Power BI and Streamlit without copying data?
- **Quick 1-Line Answer:** Both tools read the same Parquet files directly from disk without creating duplicate database copies.
- **Detailed Explanation:**  
  Power BI connects directly to `FactTravelLeg.parquet` using its native Parquet connector. Streamlit connects to `fifa_wc2026.duckdb` using Python's DuckDB library in read-only mode (`duckdb.connect(read_only=True)`). This means both reporting tools read from a single source of truth with zero data duplication.
- **Keywords to mention:** Single source of truth, zero-copy, read-only mode.

---

## 10. Professor Trap Questions & Smart Defense Strategies (Q27 – Q30)

### Q27: Why did you not use Cloud infrastructure (AWS / GCP / Azure)? Does running locally look weak?
- **Quick 1-Line Answer:** Running locally with DuckDB and Parquet is faster, completely free, and avoids unnecessary cloud carbon emissions.
- **Detailed Explanation:**  
  *"Sir/Ma'am, following modern Green Computing principles, running an always-on cloud server for an academic capstone is wasteful and costly. DuckDB gives us the exact same columnar power and SQL syntax as Google BigQuery or Snowflake, but executes in-memory on our laptop in less than 15 milliseconds. If needed in Phase 2, our Parquet files and SQL queries can be moved to AWS S3 and BigQuery in less than an hour with zero code changes."*
- **Keywords to mention:** Green Computing, cost efficiency, 15ms local execution, seamless cloud portability.

---

### Q28: What if FIFA makes last-minute changes to match venues or dates?
- **Quick 1-Line Answer:** Our pipeline is fully automated; we just drop the new schedule CSV in the Bronze folder and run `make pipeline`.
- **Detailed Explanation:**  
  Our entire project is organized using a Makefile and Python scripts. If FIFA announces a venue change tomorrow, we do not edit anything manually. We simply replace the match CSV file in the Bronze layer and type `make pipeline`. The entire pipeline cleans the data, recalculates distances, runs statistical tests, and updates the dashboard in under 10 seconds.
- **Keywords to mention:** Automated pipeline, Makefile, automated recalculation under 10 seconds.

---

### Q29: Why do Slides 2 and 6 emphasize that "Phase 1 is a proposal and no results from our own pipeline are reported"?
- **Quick 1-Line Answer:** Because university guidelines require Phase 1 to present the architecture and methodology; actual model results belong to Phase 2.
- **Detailed Explanation:**  
  In Phase 1, our goal is to prove project feasibility, design the data pipeline, and establish baseline numbers from verified academic literature (like Greenly 2026). Presenting fake or incomplete experimental results now would be unscientific. Our own pipeline outputs, machine learning models, and final dashboard numbers will be delivered in Phase 2.
- **Keywords to mention:** Phase 1 scope, feasibility & architecture, academic integrity.

---

### Q30: What is the biggest single risk in your project, and how will you handle it?
- **Quick 1-Line Answer:** The biggest risk is estimating fan travel accurately because fans do not follow fixed schedules like teams do.
- **Detailed Explanation:**  
  While team travel is 100% deterministic (we know exactly which stadium each team plays in), fan travel involves human choices. We mitigate this uncertainty by using a **Monte Carlo sensitivity analysis**: instead of assuming one single number, we test best-case, average-case, and worst-case fan travel percentages (e.g., 30%, 35%, and 40% international travel) to provide a realistic range of emissions.
- **Keywords to mention:** Fan travel uncertainty, Monte Carlo sensitivity analysis, scenario bounding.

---

## 11. Mathematical Cheat Sheet & Academic Citations

### Essential Formulas (Written Simply)

#### 1. Haversine Great-Circle Distance
$$a = \sin^2\left(\frac{\Delta \phi}{2}\right) + \cos(\phi_1) \cdot \cos(\phi_2) \cdot \sin^2\left(\frac{\Delta \lambda}{2}\right)$$
$$d = 2R \cdot \arcsin(\sqrt{a}) \quad \text{where } R = 6,371\text{ km}$$

#### 2. Aviation Leg Carbon Footprint
$$\text{CO₂e (kg)} = \text{Distance (km)} \times (1 + \text{Uplift}_{\text{detour}}) \times \text{Factor}_{\text{DEFRA}} \times \text{Passengers}$$
*(Where Uplift is +5% to +8%, and DEFRA factor includes Radiative Forcing).*

#### 3. Tukey Outlier Upper Fence (EDA - Sumit's Formula)
$$\text{Upper Fence} = Q_3 + 1.5 \times (Q_3 - Q_1)$$

---

### Academic References to Mention Naturally
- **Armbrust et al. (2021):** Developed the Lakehouse architecture concept (defends our DuckDB + Parquet design).
- **Ralph Kimball:** The pioneer of Star Schema data warehousing (defends our `FactTravelLeg` design).
- **UK DESNZ / DEFRA (2024):** Official government flight emission factors with Radiative Forcing.
- **Greenly (2026):** Published the benchmark study showing FIFA 2026 travel footprint is ~7.80 Mt.

---
*Prepared for M.Tech AIML Capstone Defense (PID-4). Good luck with your presentation!*
