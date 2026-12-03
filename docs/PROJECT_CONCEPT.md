# Project concept: Driving Style and Driver Performance in Formula 1

*Based on the topic and data presentation of 13 November 2026 (Gustave Baresch, Adriel Mazère).*

## 1. Context

- In F1, performance comes from the driver and the car together. The car sets most of the achievable pace, and the driver decides how much of it is realised.
- Regulations change regularly, so team strength can shift sharply between years. **2026** is one such reset: new power units with heavy electrical energy management, and active aerodynamics.
- Strategy factors that affect results: tyres (compounds, wear), pit stops (undercut/overcut), track position, safety cars, weather, and energy management (2026).

## 2. Subject

**Modelling individual driver performance, with driving style as an explanatory factor.**

Teammates drive nearly identical cars, so **teammate comparisons** give the cleanest view of driver skill.

Candidate definitions of "performance":

| Definition | Description |
|---|---|
| Win probability | Of a race or a championship |
| Position | Finishing or starting position |
| Teammate gap | Gap between two drivers in the same car |
| Race pace | Clean-lap speed after correcting for tyres, fuel and traffic |

## 3. Literature and positioning

| Stream | What it does | Gap |
|---|---|---|
| Driver vs. constructor (Bell et al. 2016; van Kesteren & Bergkamp) | Multilevel / Bayesian models separating driver from car. Team effects dominate, less so in the wet and on street circuits. | Uses coarse conditions and no style information |
| Race strategy | Reinforcement learning for pit and energy decisions | Often relies on proprietary data |
| Strategic interaction | Pit-stop timing between rivals modelled as a game | — |
| Driving-style description | Clustering telemetry into style types | No link to results |

**Our contribution:** measure style *relative to the teammate*, use it as a **moderator** of performance by circuit type and weather, and test whether it is **stable across regulation eras**.

## 4. Research questions

1. **Stability:** is driving style a stable driver trait, or an artefact of the car and regulations?
2. **Explanation:** does style explain where drivers gain or lose time, by circuit type and weather?
3. **Prediction:** does adding style improve race-pace predictions beyond driver and car alone?
4. **Transfer:** do style effects carry over across regulation changes (2021→2022, 2025→2026)?

## 5. Style features (all measured relative to the teammate)

| Trait | Possible measure | Main source |
|---|---|---|
| Braking | Distance before the corner where braking starts | FastF1 telemetry |
| Throttle | Distance from slowest point to full throttle | FastF1 telemetry |
| Cornering | Minimum speed through corners | FastF1 telemetry |
| Consistency | Spread of clean lap times | FastF1 laps |
| Tyre care | Pace lost per lap on the same compound | FastF1 laps + tyres |
| Racecraft | Places gained vs. expected | Jolpica results |
| Aggression | Penalties and collisions per race | OpenF1 race control |

## 6. Data

### Sources

| Source | Coverage | Contribution | Access status |
|---|---|---|---|
| FastF1 | 2018+ | Lap/sector times, telemetry, tyres, weather (**core**) | To check |
| Jolpica-F1 | 1950+ | Results, standings, pit stops, teammate pairing | To check |
| OpenF1 | 2023+ | Laps, telemetry, race control, penalties (cross-check) | To check |
| TracingInsights 2026 | 2026 | Public session telemetry for the 2026 stress test | Test-pulled ✓ |

Telemetry runs at about 8 samples/s (speed, throttle, brake, gear, DRS, position). It is available from 2018 only, and brake is recorded as on/off.

### Data types

| Type | Variables | Role |
|---|---|---|
| Continuous | Speed, RPM, throttle, distance, times, temperatures | Outcomes and style measures |
| Discrete | Gear, lap, stint, tyre age, position | Tyre wear, race context |
| Binary | Brake, rain flag, lap deleted, personal best | Braking onset; wet vs. dry |
| Nominal | Compound, team, driver, flag colour | Car and driver grouping |
| Circular | Wind direction | Needs sin/cos encoding |
| Text / codes | Race-control messages, mini-sector codes | Penalties, incidents (parsing) |

- **Nested structure:** samples within laps, laps within drivers, drivers within races. Hierarchical models are a natural fit.
- **Time series:** brake and throttle traces against distance get reduced to scalar features such as the braking point.
- **Cleaning note:** some sources store missing values as the text `"None"` in numeric columns.

## 7. Challenges and responses

| Challenge | Why it matters | Response | Status |
|---|---|---|---|
| Different cars | Car quality confounds driver skill | Compare each driver with their teammate | Tackled |
| Regulation years | Cars reset in 2022 and 2026 | Treat each change as a stability test; check 2021→2022 first | Tackled |
| Limited data | 1–2 races per driver per circuit per year | Pool across drivers and seasons; report uncertainty | Partly |
| Circularity | Fast drivers brake later, so style may just recover pace | Test the added value of style over baseline skill | Tackled |
| Telemetry resolution | About 10 m between samples at 300 km/h; brake on/off | Average over many corners and laps | Accepted |
| 2026 energy management | Brake/throttle also reflect harvesting | Decide after exploring 2026 traces | Open |
| Rare events, rookies | Little data on penalties, wet races, new drivers | Pool; flag low confidence | Partly |

## 8. Planned pipeline

1. **Fetch:** pull raw data from the four sources into `data/raw/<source>/`.
2. **Clean and merge:** harmonise driver/team IDs across sources, fix `"None"` values, build teammate pairs per race (`data/interim/`).
3. **Clean-lap filter:** remove in/out laps, safety-car laps, deleted laps and traffic-affected laps.
4. **Feature extraction:** compute style features per driver-race and take the difference to the teammate (`data/processed/`).
5. **Modelling:**
   - RQ1: within-driver correlation of style across seasons and eras.
   - RQ2: interactions of style × circuit type × weather on teammate gap.
   - RQ3: compare out-of-sample race-pace prediction with and without style features.
   - RQ4: fit on pre-2022 and evaluate on 2022+, then on 2026.

## 9. References

- A. Bell, J. Smith, C. E. Sabel, K. Jones, "Formula for success: multilevel modelling of Formula One driver and constructor performance, 1950–2014," *J. Quant. Anal. Sports*, 2016.
- E.-J. van Kesteren, T. Bergkamp, "Bayesian analysis of Formula One race results," arXiv:2203.08489.
- "Drivers of success: a Bayesian state-space model…," arXiv:2608.04629.
- "Explainable reinforcement learning for Formula One race strategy," arXiv:2501.04068.
- "Towards learning-based Formula 1 race strategies," arXiv:2512.21570.
- "Implicit centipedes," New Economic School WP297, 2026.
- Driver DNA clustering project (CS 7641); functional PCA driving-style thesis, University of Padua.
