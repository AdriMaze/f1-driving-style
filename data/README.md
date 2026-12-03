# Data

Data files are **not tracked by git** (see `.gitignore`). Only this folder layout is versioned. Anyone can rebuild the data by running the fetching scripts in `src/data/`.

```
data/
├── raw/                 # what each source returns, never edited by hand
│   ├── tracinginsights/ # <season>/<event>/<session>/laps.parquet, telemetry.parquet (2018+)
│   ├── jolpica/         # <season>/<endpoint>/page_<offset>.json: results, standings, pit stops (2018+)
│   ├── openf1/          # <year>/<session_key>_<name>/<endpoint>.json: laps, race control, stints (2023+)
│   └── coverage.csv     # one row per season, event and session (from coverage_report)
├── interim/
│   ├── jolpica/         # races, results, sprint, qualifying, drivers (tidy, one row per entity)
│   ├── laps/            # laps_<season>.parquet: every lap, Jolpica IDs, clean-lap flags
│   ├── teammate_pairs.parquet  # one row per team, race and condition (dry/wet)
│   └── exclusions.csv   # pair-races left out, by season and reason
└── processed/           # final feature tables used by the models
```

## Conventions

- File format: **Parquet** (zstd) for tables, raw JSON kept as-is for API dumps.
- Session codes: `FP1`, `FP2`, `FP3`, `Q`, `SQ`, `S`, `R`.
- Missing values: the text `"None"` written by TracingInsights is already turned into real nulls in the Parquet files.

## Fetching

The algorithm and every step are explained in [fetching_pipeline.pdf](fetching_pipeline.pdf).

```bash
.venv/bin/python -m src.data.fetch_jolpica            # ~10 min
.venv/bin/python -m src.data.fetch_openf1             # ~1 hour
.venv/bin/python -m src.data.fetch_tracinginsights    # ~2 hours, 6-8 GB
.venv/bin/python -m src.data.coverage_report          # what was fetched, and the gaps
```

Re-running a fetcher only downloads what is missing.

**Note:** lap times and telemetry come from [TracingInsights](https://github.com/TracingInsights), not FastF1 directly. Since 2026, FastF1 downloads require an F1 TV subscription; TracingInsights publishes the same FastF1 data without one.

## Cleaning and teammate pairing

```bash
.venv/bin/python -m src.data.clean_jolpica     # seconds
.venv/bin/python -m src.data.clean_laps        # ~1 min per season
.venv/bin/python -m src.data.teammate_pairs    # seconds
```

**IDs.** Every lap carries the Jolpica `season`, `round`, `driver_id` and `constructor_id`. Weekends are matched by name, then by race date; drivers by three-letter code, then car number. Anything not matched is listed in `interim/laps/unmatched.csv`.

**Clean laps** (`is_clean`). A lap is dropped if any `f_` flag is set:

| Flag | Rule |
|---|---|
| `f_lap1` | Lap 1 of a race or sprint |
| `f_pit_in`, `f_pit_out` | In-lap or out-lap |
| `f_sc_vsc` | Safety car or VSC at any point in the lap (track status 4, 6, 7) |
| `f_red_flag`, `f_red_restart` | Under red flag, or one of the 2 laps after it (pit exit, standing restart) |
| `f_deleted` | Lap time deleted (track limits) |
| `f_generated`, `f_inaccurate` | FastF1 marks the timing as generated or not accurate |
| `f_traffic` | Lap started less than 1.5 s behind another car (`--traffic-gap` to change) |
| `f_blue_flag` | Driver shown a blue flag during the lap (being lapped), from race control messages |
| `f_slow` | Slower than 110% of the session median in the same condition (dry/wet) |
| `f_no_time`, `f_unknown_compound` | Missing lap time or compound |

Each lap also records `car_ahead`, `gap_ahead`, `gap_behind` and `traffic_type`: `battle` (car ahead on the same lap), `backmarker` (car ahead is lapped), `faster_car` (car ahead has just lapped the driver) or `none`. `f_yellow` is recorded but does not exclude a lap. Laps on intermediate or wet tyres have `condition = "wet"`.

**Teammate pairs.** One row per team, race and condition; `driver_i` sorts before `driver_j`, so every difference is i minus j. A pair is `included` when both drivers have at least 10 clean laps in that condition, and at least 5 on odd and 5 on even laps. Otherwise `exclusion_reason` says why. Each row also has the qualifying gap (`quali_gap_pct`, last session both set a time in), wet share of the race, rookie and substitute flags, and retirement status. Traffic laps are left out of the pace comparison, but each driver's exposure is kept: `traffic_share`, `battle_share`, `backmarker_share`, `faster_car_share` (shares of racing laps, i.e. green-flag laps whatever the traffic) and `blue_flag_laps`, with `traffic_share_diff` = i minus j as a control. `matched_laps` / `matched_lap_gap_pct` compare only lap numbers on which both drivers have a clean lap (same fuel load), as a check on the fuel-corrected model. `teammate_pairs.apply_inclusion(pairs, 5)` re-applies another threshold.

**Known limit.** Since 2023 Jolpica reports most retirements as plain `Retired`, so mechanical failures and crashes cannot be told apart from it (`status_group = "retired"`). Race control messages (OpenF1 / TracingInsights `rcm.json`) can fill this in later.
