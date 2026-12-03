# Data

Data files are **not tracked by git** (see `.gitignore`). Only this folder layout is versioned. Anyone can rebuild the data by running the fetching scripts in `src/data/`.

```
data/
├── raw/                 # exact copies of what each source returns, never edited by hand
│   ├── fastf1/          # laps, telemetry, weather, tyres (2018+)
│   ├── jolpica/         # results, standings, pit stops (1950+)
│   ├── openf1/          # laps, race control, penalties (2023+)
│   └── tracinginsights/ # 2026 session telemetry
├── interim/             # cleaned and merged tables, teammate pairs
├── processed/           # final feature tables used by the models
└── cache/               # FastF1 HTTP cache (can be deleted at any time)
```

## Conventions

- File format: **Parquet** for tables (fast, typed), raw JSON kept as-is for API dumps.
- File naming: `<season>_<round>_<session>_<table>.parquet`, e.g. `2023_05_R_laps.parquet`.
- Session codes: `FP1`, `FP2`, `FP3`, `Q`, `SQ`, `S`, `R`.
- Missing values: convert the text `"None"` to real nulls in the cleaning step, not in `raw/`.

## Fetching

Not written yet. We'll build it step by step, one source at a time.
