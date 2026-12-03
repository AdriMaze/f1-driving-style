# Guide to `VER_HAD_2026_R1-R5.xlsx`

Cleaned race data for the two Red Bull drivers, **Max Verstappen (VER)** and **Isack Hadjar (HAD)**, over the first five races of 2026:

| Round | Race | Date |
|---|---|---|
| 1 | Australian Grand Prix | 8 Mar 2026 |
| 2 | Chinese Grand Prix | 15 Mar 2026 |
| 3 | Japanese Grand Prix | 29 Mar 2026 |
| 4 | Miami Grand Prix | 3 May 2026 |
| 5 | Canadian Grand Prix | 24 May 2026 |

The file shows the first steps of our pipeline on a small example: **cleaning** (keeping only laps that reflect a driver's real pace), **teammate pairing** (comparing two drivers who have the same car) and a first look at **driving style** measured from telemetry (how each driver brakes, takes corners and accelerates).

| Sheet | In one line |
|---|---|
| Notes | Cover page |
| Race summary | Results and pace gap, one row per race |
| Style summary | Driving-style gap, one row per race and session |
| Excluded laps | How many laps each cleaning rule removed |
| Corner style | Driving style corner by corner |
| Laps | Every race lap, kept or excluded |
| Corner laps | Braking, corner speed and throttle for every lap and corner |
| Pairs | The rows of the table used by the models |

---

## The project in short

**Topic:** driving style and driver performance in Formula 1 (Gustave Baresch, Adriel Mazère).

**Idea.** In F1, the car decides most of a driver's result. Two teammates drive the same car, so **comparing a driver with his teammate cancels the car** and isolates the driver. We measure each driver's **driving style relative to his teammate** (how he brakes, takes corners, accelerates, manages tyres) and test whether that style explains **where and by how much** he is faster or slower.

**Research questions**

1. **Stability:** is driving style a stable trait of the driver, or does it change with the car and the rules?
2. **Explanation:** does style explain the pace gap between teammates, depending on the type of circuit and the weather?
3. **Prediction:** does style measured in practice and qualifying improve the prediction of the race gap?
4. **Transfer:** do style effects survive the rule changes of 2022 and 2026?

**Data:** 2018–2025 for the main analysis, 2026 as a separate test (new cars and engines). Lap times, telemetry, results and race-control messages from public sources (see below).

### How this file ties in

The project runs in five steps. This file shows steps 2 to 4 on one pair of drivers and five races:

| Step | What it does | Where in this file | Status |
|---|---|---|---|
| 1. Fetch | Download laps, telemetry and results | (the raw data behind everything) | Done |
| 2. Clean | Keep only laps that show a driver's own pace: no pit stop, safety car, traffic, incident | Laps, Excluded laps | Done |
| 3. Pair teammates | One row per team and race; keep pairs with enough clean laps on both sides | Pairs, Race summary | Done |
| 4. Measure style and pace | Style: braking, corner speed, throttle from telemetry (consistency and tyre care from lap times come next). Pace: gap between teammates corrected for fuel and tyres | Style summary, Corner style, Corner laps; Race summary (raw gap, not yet corrected) | Started |
| 5. Models | One model and one statistical test per research question | (not in this file) | Next |

**How each part serves the questions:**

- The **clean-lap filter** and **teammate pairing** make sure the pace gap measures the drivers, not the car, safety cars or traffic. This is the outcome of questions 2 to 4.
- The **traffic share** of each driver is kept as a control, so a teammate who spent the race fighting is not mistaken for a slower one.
- The **style measures** (Style summary) are the explanatory variables:
  - repeated over races, seasons and team changes, they answer question 1 (is style stable?);
  - set against the pace gap, they answer question 2 (does it explain it?);
  - measured in qualifying, before the race, they answer question 3 (do they help predict the race?);
  - compared before and after 2022, they answer question 4.
- The **qualifying gap** is a second outcome: single-lap speed, as opposed to race pace.

**What we claim and what we don't:** the project finds **associations** between style and pace for teammates in the same car. It does not claim that changing a driver's style would make him faster, because style is not randomly assigned.

---

## Where the data comes from

| Source | What it is | What we take from it |
|---|---|---|
| **TracingInsights** (github.com/TracingInsights) | A public project that publishes the official F1 live-timing data, extracted with the FastF1 Python library, as one GitHub repository per season. Free, no account needed. | Every lap: lap and sector times, tyre compound and age, position, track status (safety car, flags), pit entry/exit, weather, and the race-control messages. **Telemetry** (car data) for races, qualifying and sprints: speed, throttle, brake, gear and position, sampled about every 5–7 m along the lap. The position of every corner of each circuit. |
| **Jolpica-F1** (api.jolpi.ca) | A free, community-run database of F1 results, the maintained successor of the Ergast API (which shut down at the end of 2024). | Official results: grid position, finishing position, status (finished / retired), points, qualifying times (Q1/Q2/Q3), and each driver's team and career seasons. |

The two sources use different names for the same things. TracingInsights uses three-letter codes and team names ("VER", "Red Bull Racing"), and Jolpica uses IDs ("max_verstappen", "red_bull"). Cleaning matches them, so every lap carries the official race, driver and team IDs. All 2026 race laps matched.

A third source, **OpenF1** (openf1.org), is downloaded for 2023 onward as a cross-check. It is not used in this file.

---

## Notes

A cover page: what the file contains, the list of clean-lap rules, the sources, and how many laps are in the sample (475 race laps, 217 clean).

---

## Race summary

One row per race. **All gaps are Verstappen minus Hadjar: a negative value means Verstappen was faster.**

| Column | Meaning |
|---|---|
| Round, Race, Date | Which race |
| VER grid / HAD grid | Starting position (1 = pole). Verstappen started 20th in Australia because he set no qualifying time. |
| VER finish / HAD finish | Official finishing position. **R** = retired (did not finish). |
| VER status / HAD status | Official result: *Finished*; *Lapped* (finished, but a lap or more behind the winner); *Retired*. Jolpica no longer gives the cause of a retirement (crash or mechanical failure). |
| VER clean laps / HAD clean laps | Number of laps kept as clean (see the rules below). Formula on the Laps sheet. |
| VER / HAD avg clean lap (s) | Average time of the clean laps, in seconds. Formula on the Laps sheet. |
| Raw pace gap VER − HAD (%) | Difference between the two averages, in % of their mean. **Not yet corrected** for tyres and fuel (see "Limits" below). |
| VER / HAD best quali (s) | Each driver's time in the last qualifying session that **both** reached |
| Quali session compared | Q3 if both reached Q3, otherwise Q2, otherwise Q1. "none" means one driver set no time at all (Verstappen in Australia, Hadjar in Miami). |
| Quali gap VER − HAD (%) | Difference of the two qualifying times, in % of their mean |
| VER / HAD racing laps | Laps run at green-flag racing speed, whether in clean air or not: everything except lap 1, pit laps, safety car, red flag, deleted laps and bad timing |
| VER / HAD in traffic (%) | Share of those racing laps started less than 1.5 s behind another car |
| VER / HAD battling (%) | Share started less than 1.5 s behind a car **on the same lap**, i.e. racing for position |
| Traffic difference VER − HAD (pts) | Difference of the two traffic shares, in percentage points. Positive means Verstappen spent more of the race stuck behind cars. |

The percentages are relative so they can be compared across circuits: 0.1 s is a bigger share of a 73 s lap in Canada than of a 98 s lap in China.

**Why the traffic columns matter.** Traffic laps are left out of the pace comparison, because a driver stuck behind another car is not showing their own pace. But that hides a difference between the teammates: one may spend the race fighting through the field while the other runs alone in clean air. The traffic columns keep that information, so the analysis can control for it. In Australia, Verstappen started 20th and was in traffic on 48% of his racing laps, against 22% for Hadjar. In China it was the other way round (43% against 60%).

**Reading the sample:**

| Race | Clean laps VER / HAD | Raw pace gap | Quali gap | In the analysis? |
|---|---|---|---|---|
| Australia | 25 / 7 | −2.2% | — | No: Hadjar retired early, fewer than 10 clean laps |
| China | 21 / 20 | −0.8% | −0.13% | Yes |
| Japan | 17 / 16 | +1.1% | +0.18% | Yes |
| Miami | 34 / 0 | — | — | No: Hadjar retired on lap 6 |
| Canada | 41 / 36 | −0.4% | −0.04% | Yes |

---

## Style summary

The driving-style gap between the two drivers, one row per race and session (qualifying and race). It is built from the corner-by-corner values of the "Corner style" sheet.

### How style is measured

Telemetry records, every few metres, the car's speed, how far the throttle pedal is pressed (0–100%) and whether the brake is on. For each corner of each lap, three numbers are taken from it:

```
speed
  ^
  |‾‾‾‾‾‾‾‾‾‾\                         /‾‾‾‾‾‾‾‾‾
  |           \                       /
  |            \                    /
  |             \_______.________/
  |  braking    ^       ^          ^   full throttle
  |  starts here|  slowest point   |   from here
  +------------>|<----->|<-------->|------------> distance
                 braking   throttle
                 distance  distance
```

| Measure | Definition | Reading |
|---|---|---|
| **Braking distance** (m) | Distance between the point where the driver starts braking and the slowest point of the corner | Smaller = brakes later, closer to the corner |
| **Minimum speed** (km/h) | Lowest speed through the corner | Higher = carries more speed through the corner |
| **Throttle distance** (m) | Distance from the slowest point to full throttle (99% or more) | Smaller = back on the power sooner |

These are three of the five style features of the project (section 9.5 of the concept). The other two, consistency and tyre care, come from lap times and are computed in the modelling step.

**Corners** come from the official corner list of each circuit. Corners closer than 150 m are one braking zone (a chicane such as T1–2 is a single braking). Zones where a driver brakes on fewer than half of the laps (fast kinks taken flat out, or a short lift) are marked "lift / flat out" and left out of the comparison.

**Laps used:** in the race, only clean laps (the same rule as for pace, so traffic and safety-car laps don't distort the braking). In qualifying, "push laps": no pit entry or exit, not deleted, and within 102% of the driver's best lap of the session.

### Columns

**All differences are Verstappen minus Hadjar.**

| Column | Meaning |
|---|---|
| Round, Race, Session | Which race; Qualifying or Race. Australia has no qualifying row because Verstappen set no time; Miami has no race row because Hadjar retired on lap 6. |
| Braking zones compared | Number of corners where both drivers braked |
| Braking diff VER − HAD (m, median) | Median over the corners of the braking-distance difference. **Negative = Verstappen brakes later.** |
| Min speed diff VER − HAD (km/h, median) | Median of the minimum-speed difference. **Positive = Verstappen is faster through the corners.** |
| Throttle diff VER − HAD (m, median) | Median of the throttle-distance difference. **Negative = Verstappen reaches full throttle sooner.** |
| VER brakes later in / faster through / full throttle sooner in | In how many of the compared corners this is true, e.g. "5 of 6" |

The median (and not the average) is used so that one odd corner does not drive the result. This is formula (3) of the concept: the median over corners of the difference between the drivers' medians over laps.

**What the sample shows:** in every race and session, Verstappen gets back to full throttle sooner (by 5 to 23 m, at most corners) and carries slightly more speed through the corners (0 to 4 km/h). Braking is mixed: he brakes later in Japan and in the Canada race, earlier in Australia, and about the same elsewhere (within ±2 m). This is one teammate pair over five races; the project looks at whether such differences are stable over seasons and whether they explain the pace gap.

---

## Excluded laps

How many laps each rule removed, for each race (R1 to R5) and driver. The first two rows give the total race laps and the clean laps. The last column is the total.

**A lap can break several rules at once** (for example an out-lap under safety car), so the reason rows add up to more than the number of excluded laps.

| Reason | Why the lap is removed |
|---|---|
| Lap 1 (standing start) | Starts from the grid, not at racing speed, with cars bunched up |
| In-lap (enters the pits) | The driver slows down to enter the pit lane |
| Out-lap (leaves the pits) | Includes the pit lane and cold tyres |
| Safety car / VSC | Everyone is forced to slow down at some point in the lap |
| Red flag | The race is stopped |
| Restart after red flag | The 2 laps after a red flag: pit exit and a new standing start |
| Lap time deleted (track limits) | Officially deleted by the stewards |
| Timing generated by FastF1 | The time was filled in by software, not measured |
| Timing marked inaccurate | FastF1 flags the timing as unreliable (often around pit stops) |
| Started < 1.5 s behind another car | Traffic: the driver was close behind another car at the start of the lap, so their pace was not their own. The Laps sheet says what kind of car (see "Traffic type"). |
| Blue flag (being lapped) | Race control showed the driver a blue flag during the lap: a faster car was about to lap them and they had to let it by, losing time |
| Slower than 110% of session median | Unusually slow lap the other flags missed: a spin, damage, a slow puncture, a drizzle shower on dry tyres |
| No lap time | No time recorded |
| Unknown tyre compound | Tyre not known, so the lap cannot be corrected for tyres |

A yellow flag alone does not remove a lap. It is local and often has no effect on lap time.

In this sample the biggest reason is traffic (210 laps), then inaccurate timing (69), slow laps (53) and safety car (50). Only one lap was removed for a blue flag: Red Bull drivers are rarely lapped. Across all 2026 races in the sample, blue flags remove 4% of race laps, mostly from the cars at the back.

---

## Corner style

The detail behind the Style summary: one row per race, session and corner (braking zone). Grey rows are "lift / flat out" zones, not compared.

| Column | Meaning |
|---|---|
| Round, Race, Session | Which race and session |
| Zone | The corner or group of corners, by official number (T1–2 = turns 1 and 2) |
| Type | **braking**: both drivers brake there on most laps; **lift / flat out**: no braking on most laps |
| VER laps / HAD laps | Number of laps whose telemetry was used |
| VER / HAD braking (m) | Median braking distance over those laps |
| Braking diff VER − HAD (m) | Difference (formula). Negative = Verstappen brakes later |
| VER / HAD min speed (km/h) | Median minimum speed |
| Min speed diff VER − HAD (km/h) | Difference (formula). Positive = Verstappen faster through the corner |
| VER / HAD to full throttle (m) | Median throttle distance |
| Throttle diff VER − HAD (m) | Difference (formula). Negative = Verstappen on full throttle sooner |

The medians are computed from the "Corner laps" sheet; the differences and the Style summary are Excel formulas.

---

## Laps

Every race lap of both drivers, one row per lap. **Green rows are clean laps kept for the analysis; red rows are excluded**, and the last columns say why. Use the filter arrows in the header to look at one race or driver.

| Column | Meaning |
|---|---|
| Round, Race, Driver, Lap | Which lap |
| Lap time (s) | Time to complete the lap, in seconds |
| Sector 1/2/3 (s) | The lap is split into three timed sectors; their sum is the lap time |
| Tyre | Compound: SOFT, MEDIUM, HARD (dry); INTERMEDIATE, WET (rain). Softer tyres are faster but wear quicker. |
| Stint | Stint number: 1 before the first pit stop, 2 after it, and so on |
| Tyre age (laps) | How many laps this set of tyres has done. Older tyres are slower. |
| Position | Race position at the end of the lap |
| Track status | Codes seen during the lap: 1 = green, 2 = yellow, 4 = safety car, 5 = red flag, 6 = VSC, 7 = VSC ending. "124" means green, then yellow, then safety car within the same lap. |
| Gap to car ahead (s) | Seconds between this driver and the last car to cross the start/finish line before them, at the start of the lap. Below 1.5 s counts as traffic. |
| Condition | dry or wet, from the tyre compound |
| Clean lap | Yes / No: the result of all the rules. **Changing it updates sheets 2 and 3.** |
| Why excluded | Every rule the lap broke |
| Air temp / Track temp (C), Rain | Weather at that moment |
| Car ahead | The car that crossed the line just before this driver at the start of the lap |
| Traffic type | Only when that car is less than 1.5 s ahead. **battle**: same lap, racing for position. **backmarker**: a lap or more down, the driver is about to lap it. **faster_car**: a lap or more up, it has just lapped the driver. **none**: no car within 1.5 s (clean air). |
| Gap to car behind (s) | Seconds until the next car crosses the line: a small value means the driver is under pressure from behind |
| Racing lap | Yes for laps run at racing speed (see the Race summary), used to compute the traffic shares |
| Teammate clean on same lap | Yes when this lap is clean **and** the teammate also has a clean lap with the same number. A formula: it updates if you change a "Clean lap" value. |

---

## Corner laps

The raw telemetry measurements: one row per driver, lap and corner, for the qualifying push laps and clean race laps of both drivers (2,767 rows). Use the filter arrows to look at one corner or one driver.

| Column | Meaning |
|---|---|
| Round, Race, Session, Driver, Lap | Which lap |
| Lap time (s), Tyre | Lap time and compound of that lap |
| Zone | The corner |
| Braking starts (m before slowest point) | Braking distance on this lap (empty: no braking) |
| Minimum speed (km/h) | Lowest speed through the corner on this lap |
| Full throttle (m after slowest point) | Throttle distance on this lap (empty: full throttle not reached before the next corner) |
| Flat out | Yes when the corner was taken without braking or lifting |

---

## Pairs

The rows of our main analysis table (`teammate_pairs`), filtered to Red Bull in these five races. In the full project there is one row per team, per race and per condition (dry/wet).

| Column | Meaning |
|---|---|
| round, race_name, constructor_id | Race and team |
| condition | dry or wet. A race with rain gives two rows. |
| driver_i, driver_j | The two teammates, in alphabetical order of their ID, so each pair appears once. Here driver_i = hadjar, so differences are Hadjar minus Verstappen: **the opposite sign of the Race summary sheet**. |
| clean_laps_i / _j | Clean laps of each driver |
| clean_laps_odd / _even | The same, on odd and on even lap numbers. Later, style is measured on one half and pace on the other, so the two measures are not computed from the same laps. |
| wet_share | Share of the race's clean laps run on wet tyres. A race is "wet" from 20%. |
| quali_session, quali_gap_pct | As in the Race summary, in percent units (0.13 = 0.13%) |
| rookie_in_pair | One of the two is in his first F1 season. Hadjar debuted in 2025, so no. |
| dnf_in_pair | At least one of the two did not finish |
| included | The pair counts in the analysis: both drivers have at least 10 clean laps, with at least 5 odd and 5 even |
| exclusion_reason | Why not, otherwise. Here Australia and Miami: `too_few_clean_laps`. |
| traffic_share_i / _j | Share of each driver's racing laps spent in traffic |
| traffic_share_diff | traffic_share_i minus traffic_share_j (as a fraction: 0.17 = 17 points). It will be a control variable in the models. |

---

## Limits to keep in mind

1. **The raw pace gap is not a final result.** It compares plain averages. If one driver's clean laps came early in the race (heavy fuel) or on older tyres, the average is biased. In Australia, Hadjar's 7 clean laps were all between laps 3 and 10, on a nearly full tank, while Verstappen's came between laps 16 and 57, on a lighter car. That alone makes Hadjar look 2.2% slower. The next step fits a model per race that corrects each lap for fuel (lap number), tyre compound and tyre age, then compares the drivers.
2. **Traffic is measured only at the start/finish line,** once per lap. A driver who catches a car halfway round the lap is only counted in traffic from the next lap. Blue flags, which come from race control messages, are timed exactly.
3. **Three races out of five qualify** for the teammate comparison. Retirements are not random (crashes, failures), so the project reports every excluded race and why.
4. **Telemetry is coarse.** There is one sample every 5–7 m, and the brake is recorded only as on or off (not how hard the driver presses). A single corner on a single lap is imprecise; medians over many laps and corners make the comparison reliable, which is why the project pools races and seasons.
5. **2026 energy management.** Since 2026, drivers also lift off and brake to recharge the battery. Part of a braking or throttle difference can be an energy strategy rather than a driving style. The concept treats 2026 as exploratory for this reason.
6. **2026 is a new set of rules** (new power units with heavy energy management), so in the project 2026 is a separate test, not part of the main 2018–2025 analysis.

---

## Open considerations

### Comparing laps at the same fuel load

A car burns fuel every lap, so it gets lighter and faster as the race goes on. If one driver's clean laps come early in the race and the other's come late, a plain average compares a heavy car with a light one. (This is what happens in Australia, see Limits, point 1.)

An intuitive fix is to compare the drivers **only on identical lap numbers**: on lap 20 both cars have covered the same distance, so, if they started with the same amount of fuel, they carry the same fuel load and see the same track.

We tested this on the sample and decided **not to use it as the main comparison**, for now:

| Race | Laps clean for both drivers | Gap on all clean laps | Gap on identical laps only |
|---|---|---|---|
| Australia | 0 | −2.2% | — |
| China | 4 | −0.8% | −0.8% |
| Japan | 1 | +1.1% | +0.1% |
| Canada | 23 | −0.4% | −0.2% |

- **It throws away most of the data.** Verstappen and Hadjar often ran close together, and when one is right behind the other, his lap counts as traffic. Across all included teammate pairs in the sample (2023 and 2026), the median keeps about 18 identical laps per race, out of 50 to 70.
- **It does not fix tyres.** On the same lap, the two drivers can be on different compounds or tyre ages, because they pit at different times (in Canada, only 74% of the identical laps were on the same compound).
- **Equal starting fuel is an assumption.** Teammates usually start with the same fuel, but it is a team decision and it is not in the data.
- **The planned model handles fuel already.** Formula (1) of the project concept gives both drivers the same fuel effect per lap number and corrects for tyres, while keeping every clean lap.

The identical-lap comparison remains a useful **robustness check** once the model is fitted: if both approaches give similar gaps, the fuel correction works.

### Qualifying: fuel is to be decided

In qualifying, cars run with very little fuel, and teams can choose slightly different amounts for each driver (for example for the number of laps planned in a run). A few kilograms matter: roughly 0.03 s per kg, which is the size of some qualifying gaps (0.04% in Canada is about 0.03 s). Whether teammates run the same fuel in qualifying cannot be seen in the data, so it is listed as an assumption to discuss.

