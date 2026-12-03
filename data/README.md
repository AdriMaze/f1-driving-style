# Data

Data files are **not tracked by git** (see `.gitignore`). Only this folder layout is versioned. Anyone can rebuild the data by running the fetching scripts in `src/data/`.

```
data/
├── raw/                 # what each source returns, never edited by hand
│   ├── tracinginsights/ # <season>/<event>/<session>/laps.parquet, telemetry.parquet (2018+)
│   ├── jolpica/         # <season>/<endpoint>/page_<offset>.json: results, standings, pit stops (2018+)
│   ├── openf1/          # <year>/<session_key>_<name>/<endpoint>.json: laps, race control, stints (2023+)
│   └── coverage.csv     # one row per season, event and session (from coverage_report)
├── interim/             # cleaned and merged tables, teammate pairs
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
