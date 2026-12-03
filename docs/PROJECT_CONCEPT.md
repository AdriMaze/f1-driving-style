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
5. **Modelling and testing:** one model and one formal test per research question, plus robustness checks (see section 9).

## 9. Research design

### 9.1 Notation

| Symbol | Meaning | Symbol | Meaning |
|---|---|---|---|
| $i,\ j(i)$ | Driver and their teammate | $r$ | Race (season $s(r)$, circuit $c(r)$) |
| $k$ | Team (car) | $\ell,\ m$ | Lap, corner |
| $t_{ir\ell}$ | Lap time (s) | $a_{ir\ell}$ | Tyre age (laps) on compound $q$ |
| $x^f_{ir}$ | Style feature $f$ of driver $i$ in race $r$ | $z_r$ | Context: circuit type, wet flag |

The unit of analysis is the **teammate pair in a race** $(i,j,r)$. Each pair enters once, with drivers ordered by a fixed ID, so $\Delta_{ijr} = -\Delta_{jir}$ is never double-counted. Both drivers share the car, so the **car effect cancels in every teammate difference**. This assumes equal machinery; known exceptions (one-car upgrades, reliability failures) are flagged.

### 9.2 Outcome: corrected race pace and teammate gap

On clean laps of race $r$:

$$t_{ir\ell} = \mu_r + \underbrace{\phi_r\,\ell}_{\text{fuel}} + \underbrace{\tau_q + \kappa_q\,a_{ir\ell}}_{\text{tyre compound and wear}} + \eta_{ir} + \varepsilon_{ir\ell} \qquad (1)$$

This is estimated by OLS per race. $\eta_{ir}$ is the corrected race pace. The outcome is the teammate gap in % of the median lap $\bar t_r$:

$$\Delta_{ijr} = 100\,\frac{\hat\eta_{ir} - \hat\eta_{jr}}{\bar t_r} \qquad (\Delta<0:\ i \text{ faster}) \qquad (2)$$

**Clean laps** exclude in/out laps, SC/VSC laps, deleted laps, lap 1, and laps started less than 1.5 s behind another car. The secondary outcome is the qualifying gap.

### 9.3 Style features

Telemetry is interpolated onto a common distance grid, and corners are taken from FastF1 circuit info. Each feature is differenced against the teammate **at the same corner** (this removes corner geometry), then aggregated with medians:

$$\tilde x^f_{ijr} = \operatorname{median}_m\Big[\operatorname{median}_\ell\, x^f_{i\ell m} - \operatorname{median}_\ell\, x^f_{j\ell m}\Big] \qquad (3)$$

| Feature | Formal definition (lap $\ell$, corner $m$) |
|---|---|
| Braking point | $b_{\ell m} = d^{\text{apex}}_m - \min\lbrace d < d^{\text{apex}}_m : \text{brake}(d)=1\rbrace$ (m) |
| Throttle pick-up | $p_{\ell m} = \min\lbrace d > d_{v_{\min}} : \text{throttle}(d) \ge 99\%\rbrace - d_{v_{\min}}$ (m) |
| Cornering | $v^{\min}_{\ell m} = \min_{d \in m} v(d)$ (km/h) |
| Consistency | MAD of corrected clean-lap residuals, minus teammate's |
| Tyre care | Driver-specific wear slope $\hat\kappa_{iq}$ (s/lap) from (1), minus teammate's |
| Racecraft | $(\text{grid}-\text{finish})_i - (\text{grid}-\text{finish})_j$, classified finishers only |
| Aggression | Penalties and collisions per race; Poisson rate ratio vs. teammate |

Features are standardised (z-scores) before modelling.

### 9.4 Models by research question

**RQ1: stability.** Paired-comparison model with a latent style level per driver:

$$\tilde x^f_{ijr} = \sigma^f_i - \sigma^f_j + e_{ijr}, \qquad \sigma^f_i \sim \mathcal N(0,\omega_f^2),\ e_{ijr} \sim \mathcal N(0,\psi_f^2) \qquad (4)$$

The levels are identified because drivers change teammates over time (the *teammate graph* must be connected, and we check this). Stability is measured by the **repeatability** $R_f = 2\omega_f^2 / (2\omega_f^2 + \psi_f^2)$. We also estimate $\sigma^f_i$ separately before and after 2022 and correlate the two.

**RQ2: explanation.**

$$\Delta_{ijr} = (u_i - u_j) + \tilde{\mathbf x}_{ijr}^\top\boldsymbol\gamma + (\tilde{\mathbf x}_{ijr} \otimes \mathbf z_r)^\top\boldsymbol\delta + \nu_{ijr} \qquad (5)$$

$u_i$ is baseline skill (random effect), so style must explain the gap *beyond* average skill, which handles the circularity concern. $\boldsymbol\delta$ shows how the effect of style changes with circuit type and weather. Circuit types (street / high-speed / technical) come from $k$-means on speed profiles.

**RQ3: prediction.** We compare $M_0$ (skill and context) with $M_1 = M_0 +$ style. To avoid leakage, style is measured on **practice and qualifying of the same weekend**. Learners are the mixed model (5) and gradient boosting. Validation uses **rolling-origin CV by season** (train ≤ $s$, test $s+1$). Metrics: RMSE, MAE, and Spearman for positions.

**RQ4: transfer.** Model (5) is refitted with era-specific $\boldsymbol\gamma^{(e)}$, $e \in \lbrace$2018–21, 2022–25$\rbrace$. We then train on 2018–21, test on 2022–25, and compare with a model retrained in-era. 2026 is an out-of-sample stress test.

### 9.5 Statistical tests

| RQ | $H_0$ | Test |
|---|---|---|
| 1 | No persistent style: $\omega_f^2 = 0$ | LR test with $\tfrac12\chi^2_0 + \tfrac12\chi^2_1$ mixture (variance on boundary); bootstrap CI for $R_f$ |
| 1 | Style uncorrelated across eras | Pearson/Spearman on $\hat\sigma^{\text{pre}}_i$ vs. $\hat\sigma^{\text{post}}_i$, bootstrap CI |
| 2 | $\gamma_f = 0$ | Wald $t$-tests, SEs clustered by race |
| 2 | $\boldsymbol\delta = \mathbf 0$ | Joint Wald $F$-test; LR test |
| 3 | Style adds no predictive value | Diebold–Mariano and paired bootstrap on out-of-sample loss differences |
| 4 | $\boldsymbol\gamma^{(1)} = \boldsymbol\gamma^{(2)}$ | Chow-type Wald test on era interactions |
| All | Results are an artefact of pairing | Permutation test: shuffle teammate labels within team-season, 1,000 draws |

- **Multiple testing:** $\alpha = 0.05$, Benjamini–Hochberg FDR at 5%. Effect sizes are always reported with CIs.
- **Power:** about $8 \times 22 \times 10 \approx 1{,}750$ pair-races (2018–25). With $n \approx 1{,}500$ the minimum detectable correlation is $|\rho| \approx 2.8/\sqrt n \approx 0.07$ (80% power). Wet races only ($n \approx 150$): $|\rho| \approx 0.23$, so wet results are exploratory.
- **Circularity check:** sample splitting, with style measured on odd laps and pace on even laps.
- **Diagnostics:** residual and Q–Q plots, VIF between style features (PCA as fallback).

### 9.6 Graphical analysis plan

| Stage | Figure | Purpose |
|---|---|---|
| Data quality | Missing-value heatmap (variable × season); lap-time histograms per race | Gaps, outliers, `"None"` values |
| | Clean vs. removed laps over race distance | Check the clean-lap filter |
| Telemetry | Speed/throttle/brake vs. distance, teammates overlaid, braking point annotated | Validate feature extraction |
| | Track map coloured by teammate delta per mini-sector | Where time is gained |
| Style | Feature distributions; correlation heatmap; PCA biplot of drivers | Redundancy; style map |
| RQ1 | Season $s$ vs. $s+1$ scatter with 45° line; pre/post-2022 slope chart; $R_f$ with CIs | Stability |
| RQ2 | Forest plot of $\gamma_f$, $\delta_f$; marginal effects by circuit type and wet/dry | Where style matters |
| RQ3 | Out-of-sample RMSE per season, $M_0$ vs. $M_1$; predicted vs. observed | Added predictive value |
| RQ4 | Era-specific coefficients side by side; 2026 vs. 2025 traces at the same corner | Transfer |
| Diagnostics | Residual and Q–Q plots; permutation null distribution | Model validity |

Conventions: one fixed colour per team, with teammates solid vs. dashed. Uncertainty is always shown. All figures are generated by code into `reports/figures/`.

### 9.7 Robustness checks

- Traffic threshold 1 s and 2 s; qualifying gap as an alternative outcome.
- Excluding rookies, mid-season swaps, and races with a mechanical issue for one driver.
- FastF1 vs. OpenF1 cross-check (2023+).
- Throttle threshold 99% vs. 95%.

### 9.8 Code and data validation

- **Unit tests** (`pytest`) on synthetic traces with a known braking point, minimum speed and throttle pick-up.
- **Data checks:** unique (season, round, driver, lap); plausible lap times; exactly two drivers per team-race; antisymmetry $\Delta_{ijr} = -\Delta_{jir}$.
- **Reproducibility:** fixed seeds, raw data never edited, all outputs rebuilt from scripts.

## 10. References

- A. Bell, J. Smith, C. E. Sabel, K. Jones, "Formula for success: multilevel modelling of Formula One driver and constructor performance, 1950–2014," *J. Quant. Anal. Sports*, 2016.
- E.-J. van Kesteren, T. Bergkamp, "Bayesian analysis of Formula One race results," arXiv:2203.08489.
- "Drivers of success: a Bayesian state-space model…," arXiv:2608.04629.
- "Explainable reinforcement learning for Formula One race strategy," arXiv:2501.04068.
- "Towards learning-based Formula 1 race strategies," arXiv:2512.21570.
- "Implicit centipedes," New Economic School WP297, 2026.
- Driver DNA clustering project (CS 7641); functional PCA driving-style thesis, University of Padua.
