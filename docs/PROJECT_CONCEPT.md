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

The first five describe driving **style**; racecraft and aggression describe race **behaviour** and play a different role (see 9.5).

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
| Circularity | Fast drivers brake later, so style may just recover pace | Control for baseline skill; odd/even lap split; racecraft kept out of pace models | Tackled |
| Telemetry resolution | About 10 m between samples at 300 km/h; brake on/off | Average over many corners and laps | Accepted |
| 2026 energy management | Brake/throttle also reflect harvesting | Decide after exploring 2026 traces | Open |
| Rare events, rookies | Little data on penalties, wet races, new drivers | Pool; flag low confidence | Partly |
| Reverse causality | Damage or fuel saving changes both style and pace | Flag and drop affected races; claim association only | Accepted |
| Car–style fit | A car may suit one driver's style | Driver vs. car-stint variance split via team switchers | Tackled |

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

### 9.2 Scope: which definition of performance

| Definition | Role | Reason |
|---|---|---|
| Race pace (teammate gap $\Delta$) | **Primary outcome** | Continuous, corrected for tyres and fuel, car effect cancels |
| Qualifying gap | Secondary outcome | Cleanest single-lap comparison, no strategy noise |
| Finishing position / points gap | Secondary, behaviour only | Driven by strategy, reliability and racecraft; used to study racecraft |
| Win probability | **Out of scope** | Mostly determined by the car; a within-team design cannot speak to it |

**Period:** main analysis 2018–2025 (telemetry available); 2026 as a separate stress test. Main races only. Sprint races are excluded from outcomes (short, different incentives), but sprint-weekend sessions feed RQ3 inputs.

### 9.3 Outcome: corrected race pace and teammate gap

On clean laps of race $r$:

$$t_{ir\ell} = \mu_r + \underbrace{\phi_r\,\ell}_{\text{fuel + track}} + \underbrace{\tau_q + (\kappa_q + \kappa_{iq})(a_{ir\ell} - \bar a_r)}_{\text{tyre compound and wear}} + \eta_{ir} + \varepsilon_{ir\ell} \qquad (1)$$

This is estimated by OLS per race, with $\sum_i \eta_{ir} = 0$ and $\sum_i \kappa_{iq} = 0$ for identification.

- $\kappa_q$ is the common wear rate of compound $q$; $\kappa_{iq}$ is driver $i$'s deviation from it, which defines *tyre care*.
- Tyre age is centred at the race mean $\bar a_r$, so $\eta_{ir}$ is pace **at average tyre age**. Pace and tyre care are separate quantities.
- Fuel and tyre age are separately identified because tyre age resets at pit stops while lap number does not. $\phi_r$ also absorbs track evolution; the two cannot be separated, which doesn't matter for teammate differences.
- In mixed-weather races, (1) is fitted separately on dry-tyre and wet-tyre laps.

The **primary outcome** is the teammate gap in % of the median lap $\bar t_r$:

$$\Delta_{ijr} = 100\,\frac{\hat\eta_{ir} - \hat\eta_{jr}}{\bar t_r} \qquad (\Delta<0:\ i \text{ faster}) \qquad (2)$$

**Clean laps** exclude in/out laps, SC/VSC laps, deleted laps, lap 1, and laps started less than 1.5 s behind another car. The secondary outcome is the qualifying gap (best lap of the last session both drivers took part in).

### 9.4 Sample and inclusion rules

| Case | Rule |
|---|---|
| Minimum data | Pair-race kept only if **both** drivers have ≥ 10 clean laps (≥ 5 on each half of the odd/even split). Sensitivity: 5 and 15. |
| Retirements (DNF) | Kept if the threshold was reached before retiring. Reason recorded; mechanical failures and damage flagged and dropped in a robustness check. |
| Wet and mixed races | *Wet* if ≥ 20% of clean laps are on intermediate/wet tyres. In mixed races, (1) is fitted per condition and each condition gives its own pair observation. |
| Substitutes, swaps | Included if the threshold is met; pairs are defined per race. |
| Rookies | Included and flagged; excluded in a robustness check. |
| Missing telemetry | Dropped from telemetry features only; lap-based features kept. |

**Missing data are not random** (retirements, crashes and short wet races are linked to performance). We report excluded pair-races by reason and season, and compare included and excluded pairs on qualifying gap. A large difference is reported as a selection limit.

### 9.5 Style and behaviour features

Telemetry is interpolated onto a common distance grid. Corners come from FastF1 circuit info; availability for every season is checked during fetching, with speed minima as a fallback. Each feature is differenced against the teammate **at the same corner** (this removes corner geometry), then aggregated with medians:

$$\tilde x^f_{ijr} = \operatorname{median}_m\Big[\operatorname{median}_\ell\, x^f_{i\ell m} - \operatorname{median}_\ell\, x^f_{j\ell m}\Big] \qquad (3)$$

| Feature | Formal definition (lap $\ell$, corner $m$) | Group |
|---|---|---|
| Braking point | $b_{\ell m} = d^{\text{apex}}_m - \min\lbrace d < d^{\text{apex}}_m : \text{brake}(d)=1\rbrace$ (m) | Style |
| Throttle pick-up | $p_{\ell m} = \min\lbrace d > d_{v_{\min}} : \text{throttle}(d) \ge 99\%\rbrace - d_{v_{\min}}$ (m) | Style |
| Cornering | $v^{\min}_{\ell m} = \min_{d \in m} v(d)$ (km/h) | Style |
| Consistency | $\text{MAD}_\ell(\hat\varepsilon_{ir\ell}) - \text{MAD}_\ell(\hat\varepsilon_{jr\ell})$, residuals of (1) | Style |
| Tyre care | $\sum_q w_q(\hat\kappa_{iq} - \hat\kappa_{jq})$ over compounds both used, $w_q$ = share of laps, ≥ 5 clean laps each | Style |
| Racecraft | $(\text{grid}-\text{finish})_i - (\text{grid}-\text{finish})_j$, classified finishers only | Behaviour |
| Aggression | Penalties and collisions; driver rate from a Poisson model (RQ1) | Behaviour |

**Two groups with different roles:**
- **Style features** (5) describe *how* the car is driven. They are the predictors in RQ2–RQ4.
- **Behaviour features** are *not* used to explain the pace gap. Racecraft is partly a consequence of pace, so it would be circular. Aggression is mostly zero per race. Both are studied for stability in RQ1, and racecraft is related to the points gap in a secondary analysis.

Consistency and tyre care come from the same laps as the outcome, so they are estimated on **odd laps** and $\Delta$ on **even laps** (sample splitting). Features are standardised (z-scores) before modelling.

### 9.6 Models by research question

**RQ1: stable trait or car artefact?** Each driver has a permanent style level $\sigma^f_i$ plus a deviation $\zeta^f_{ik}$ per *stint* with team $k$ (one driver, one team, consecutive seasons; cut at each regulation change):

$$\tilde x^f_{ijr} = (\sigma^f_i + \zeta^f_{ik}) - (\sigma^f_j + \zeta^f_{jk}) + e_{ijr}, \qquad \sigma^f_i \sim \mathcal N(0,\omega_f^2),\ \zeta^f_{ik} \sim \mathcal N(0,\lambda_f^2),\ e_{ijr} \sim \mathcal N(0,\psi_f^2) \qquad (4)$$

- **Identification:** the teammate graph must be connected (checked), and $\sum_i \sigma^f_i = 0$. $\omega_f^2$ and $\lambda_f^2$ are separated by **team switchers**, whose style is seen in several cars.
- **Variance shares:** driver trait $R_f = \omega_f^2/V_f$, car/stint $C_f = \lambda_f^2/V_f$, noise $\psi_f^2/(2V_f)$, with $V_f = \omega_f^2 + \lambda_f^2 + \psi_f^2/2$.
- **Answer:** a *stable trait* if $R_f$ is large and clearly above $C_f$; a *car or regulation artefact* if $C_f$ dominates.
- **Team-switch event study:** style in the last stint before vs. first stint after each move, correlated across switchers.
- **Aggression:** $N_{ir} \sim \text{Poisson}(\lambda_{ir})$, $\log\lambda_{ir} = \beta_0 + \sigma^{\text{agg}}_i + \zeta^{\text{agg}}_{ik}$, same decomposition on the log scale.

**RQ2: explanation.** Five style features only:

$$\Delta_{ijr} = (u_i - u_j) + \tilde{\mathbf x}_{ijr}^\top\boldsymbol\gamma + (\tilde{\mathbf x}_{ijr} \otimes \mathbf z_r)^\top\boldsymbol\delta + \nu_{ijr} \qquad (5)$$

- $u_i$ is baseline skill (random effect), so style must explain the gap *beyond* average skill.
- $\boldsymbol\gamma$ is the average effect of style; $\boldsymbol\delta$ is how it changes with circuit type and weather.
- **Circuit types:** $k$-means on speed profiles (full-throttle share, mean corner speed, corners per km). $k=3$ expected (street / high-speed / technical), checked with silhouette scores and re-run with $k=2,4$.
- **Where on track:** descriptive breakdown of the teammate delta by mini-sector and corner type (slow, medium, fast).
- **Secondary (behaviour):** points gap regressed on racecraft, controlling for $\Delta$.

**RQ3: prediction.** $M_0$ (skill and context) vs. $M_1 = M_0 +$ style. Every input must be known **before the race starts**:
- Telemetry features from **practice and qualifying of the same weekend** (sprint weekends: FP1, sprint quali, quali).
- Consistency and tyre care as the driver's **exponentially weighted average over previous races only** (half-life 5 races).
- $u_i$, scaler and circuit clusters fitted on training seasons only.

Learners: mixed model (5) and gradient boosting. **Rolling-origin CV by season** (train ≤ $s$, test $s+1$). Metrics: RMSE, MAE, and **sign accuracy** (share of races where the faster teammate is correctly predicted).

**RQ4: transfer.** Model (5) refitted with era-specific $\boldsymbol\gamma^{(e)}$, $e \in \lbrace$2018–21, 2022–25$\rbrace$. Train on 2018–21, test on 2022–25, and compare with a model retrained in-era. 2026 is an out-of-sample stress test.

### 9.7 Statistical tests

| RQ | $H_0$ | Test |
|---|---|---|
| 1 | No persistent style: $\omega_f^2 = 0$ | LR test with $\tfrac12\chi^2_0 + \tfrac12\chi^2_1$ mixture; bootstrap CI for $R_f$ |
| 1 | No car/stint dependence: $\lambda_f^2 = 0$ | Same boundary LR test; parametric bootstrap CI for $R_f - C_f$ |
| 1 | Style does not survive a team switch | Spearman before vs. after switch, across switchers; permutation $p$-value |
| 1 | Style uncorrelated across eras | Pearson/Spearman on $\hat\sigma^{\text{pre}}_i$ vs. $\hat\sigma^{\text{post}}_i$, bootstrap CI |
| 1 | No persistent aggression | LR test on the Poisson random-effect variance |
| 2 | $\gamma_f = 0$ | Wald $t$-tests, SEs clustered by race |
| 2 | $\boldsymbol\delta = \mathbf 0$ | Joint Wald $F$-test; LR test |
| 2 | Racecraft does not convert pace into points | Wald test on racecraft, controlling for $\Delta$ |
| 3 | Style adds no predictive value | Diebold–Mariano and paired bootstrap on out-of-sample loss differences |
| 4 | $\boldsymbol\gamma^{(1)} = \boldsymbol\gamma^{(2)}$ | Chow-type Wald test on era interactions |
| All | Results are an artefact of pairing | Permutation test: shuffle teammate labels within team-season, 1,000 draws |

- **Multiple testing:** $\alpha = 0.05$, Benjamini–Hochberg FDR at 5% across 5 style features × contexts. Effect sizes always with CIs.
- **Power:** about $8 \times 22 \times 10 \approx 1{,}750$ pair-races (2018–25). With $n \approx 1{,}500$ the minimum detectable correlation is $|\rho| \approx 2.8/\sqrt n \approx 0.07$ (80% power). Wet races only ($n \approx 150$): $|\rho| \approx 0.23$, so wet results are exploratory.
- **Circularity check:** odd/even lap split, plus a re-run of RQ2 with style measured in qualifying only.
- **Diagnostics:** residual and Q–Q plots, VIF between style features (PCA as fallback).

### 9.8 What counts as an answer

| RQ | "Yes" if | "No" if |
|---|---|---|
| 1 | $R_f$ significantly > 0 and above $C_f$; style correlated across team switches and eras | $C_f \ge R_f$ or $\omega_f^2$ not significant: style follows the car |
| 2 | Some $\gamma_f$ or $\boldsymbol\delta$ significant after FDR, stable under sample splitting and robustness checks | Nothing significant, or effects vanish under sample splitting |
| 3 | $M_1$ beats $M_0$ out of sample (DM test, $p<0.05$) in most test seasons | No significant loss reduction, or gain in only one season |
| 4 | Era coefficients not significantly different; cross-era loss close to in-era loss | Significant Chow test and clear loss increase across eras |

Each answer is given per feature (style can be stable for braking but car-dependent for cornering). Mixed answers are reported as such.

### 9.9 Graphical analysis plan

| Stage | Figure | Purpose |
|---|---|---|
| Data quality | Exclusion flow chart: pair-races left after each inclusion rule | Transparency of the sample |
| | Missing-value heatmap (variable × season); lap-time histograms per race | Gaps, outliers, `"None"` values |
| | Clean vs. removed laps over race distance | Check the clean-lap filter |
| Telemetry | Speed/throttle/brake vs. distance, teammates overlaid, braking point annotated | Validate feature extraction |
| | Track map coloured by teammate delta per mini-sector | Where time is gained |
| Style | Feature distributions; correlation heatmap; PCA biplot of drivers | Redundancy; style map |
| RQ1 | Stacked bars of variance shares (driver / car-stint / noise) per feature, with CIs | Trait vs. car artefact |
| | Team-switch event study: style before vs. after each move | Does style follow the driver? |
| | Season $s$ vs. $s+1$ scatter with 45° line; pre/post-2022 slope chart | Stability over time |
| RQ2 | Forest plot of $\gamma_f$, $\delta_f$; marginal effects by circuit type and wet/dry | Where style matters |
| RQ3 | Out-of-sample RMSE and sign accuracy per season, $M_0$ vs. $M_1$; predicted vs. observed | Added predictive value |
| RQ4 | Era-specific coefficients side by side; 2026 vs. 2025 traces at the same corner | Transfer |
| Diagnostics | Residual and Q–Q plots; permutation null distribution | Model validity |

Conventions: one fixed colour per team, teammates solid vs. dashed. Uncertainty is always shown. All figures are generated by code into `reports/figures/`.

### 9.10 Robustness checks

- Traffic threshold 1 s and 2 s; qualifying gap as an alternative outcome.
- Excluding rookies, mid-season swaps, and races with a mechanical issue for one driver.
- FastF1 vs. OpenF1 cross-check (2023+).
- Throttle threshold 99% vs. 95%.

### 9.11 Code and data validation

- **Unit tests** (`pytest`) on synthetic traces with a known braking point, minimum speed and throttle pick-up.
- **Data checks:** unique (season, round, driver, lap); plausible lap times; exactly two drivers per team-race; antisymmetry $\Delta_{ijr} = -\Delta_{jir}$.
- **Reproducibility:** fixed seeds, raw data never edited, all outputs rebuilt from scripts.

### 9.12 Assumptions

| # | Assumption | Used in | Check / response if violated |
|---|---|---|---|
| A1 | Teammates have equal machinery | All | Flag one-car upgrades, damage, failures; robustness without them |
| A2 | Fuel burn and track evolution are linear in lap number | (1) | Residuals vs. lap; quadratic term as robustness |
| A3 | Tyre wear is linear in tyre age within a stint | (1) | Residuals vs. tyre age; piecewise "cliff" term as robustness |
| A4 | Clean laps reflect free-air pace (no traffic, team orders, fuel saving) | (1), (2) | Traffic filter, 1–2 s thresholds; races with confirmed team orders flagged |
| A5 | ~10 m telemetry resolution is enough when averaged over many corners and laps | Style | Unit tests on synthetic traces; OpenF1 comparison 2023+ |
| A6 | The teammate graph is connected | RQ1–2 | Checked; disconnected components analysed separately |
| A7 | Random effects and errors are normal with constant variance | (4), (5) | Q–Q and residual plots; cluster-robust SEs; bootstrap CIs |
| A8 | Pair-races independent given random effects and context | Tests | SEs clustered by race; block bootstrap by race |
| A9 | Style effects are linear and additive | (5) | Gradient boosting in RQ3 captures non-linearity |
| A10 | Circuit types summarise track character | RQ2 | Silhouette scores; re-run with $k=2,4$ |
| A11 | Missing at random given covariates | All | Exclusion report; included vs. excluded comparison |
| A12 | FastF1 corner positions exist for every season | Style | Verified during fetching; fallback from speed minima |

### 9.13 Interpretation and limits

- **Association, not causation.** Style isn't randomly assigned. A driver with damage, or told to save fuel or tyres, drives differently *because* the situation differs (reverse causality). RQ2–RQ4 estimate **associations** conditional on skill and context; we don't claim that changing a driver's style would change their pace.
- **Relative, not absolute.** Everything is relative to the teammate. Comparisons with drivers in other cars go only through the connected teammate graph in RQ1.
- **Car–style fit is only partly separated.** Model (4) relies on team switchers; with few of them, $\omega_f^2$ and $\lambda_f^2$ are imprecise, and the CIs will show it.
- **2026 is exploratory.** Brake and throttle traces also reflect energy harvesting, and one season gives little data.
- **Wet-weather results are exploratory** because of the small sample.

## 10. References

- A. Bell, J. Smith, C. E. Sabel, K. Jones, "Formula for success: multilevel modelling of Formula One driver and constructor performance, 1950–2014," *J. Quant. Anal. Sports*, 2016.
- E.-J. van Kesteren, T. Bergkamp, "Bayesian analysis of Formula One race results," arXiv:2203.08489.
- "Drivers of success: a Bayesian state-space model…," arXiv:2608.04629.
- "Explainable reinforcement learning for Formula One race strategy," arXiv:2501.04068.
- "Towards learning-based Formula 1 race strategies," arXiv:2512.21570.
- "Implicit centipedes," New Economic School WP297, 2026.
- Driver DNA clustering project (CS 7641); functional PCA driving-style thesis, University of Padua.
