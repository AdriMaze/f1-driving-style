# Driving Style and Driver Performance in Formula 1

Data science project by Gustave Baresch and Adriel Mazère.

We measure each Formula 1 driver's **driving style relative to their teammate**. We then test whether style explains **where and how much** drivers gain or lose performance, and whether style stays stable across regulation changes (2022, 2026).

The full project concept is in [docs/PROJECT_CONCEPT.md](docs/PROJECT_CONCEPT.md). The original slides are in [docs/f1_project_presentation.pdf](docs/f1_project_presentation.pdf).

## Research questions

1. Is driving style a stable driver trait, or an artefact of the car and regulations?
2. Does style explain where drivers gain or lose time, by circuit type and weather?
3. Does adding style improve predictions of race pace beyond driver and car alone?
4. Do style effects transfer across regulation changes?

## Data sources

| Source | Coverage | Used for | Raw folder |
|---|---|---|---|
| [TracingInsights](https://github.com/TracingInsights) | 2018 onward | Lap/sector times, per-lap telemetry, tyres, weather (core source; FastF1 data, no F1 TV account needed) | `data/raw/tracinginsights/` |
| [Jolpica-F1](https://github.com/jolpica/jolpica-f1) | 2018 onward | Results, standings, pit stops, teammate pairing | `data/raw/jolpica/` |
| [OpenF1](https://openf1.org) | 2023 onward | Cross-check for recent seasons, race control and penalties | `data/raw/openf1/` |

Data files are **not committed** to git. See [data/README.md](data/README.md).

## Project structure

```
├── data/
│   ├── raw/            # untouched downloads, one sub-folder per source
│   ├── interim/        # cleaned / merged, not yet model-ready
│   ├── processed/      # final feature tables used for modelling
│   └── fetching_pipeline.pdf  # how the data is fetched
├── docs/               # presentation and project concept
├── notebooks/          # exploration and analysis notebooks
├── reports/figures/    # exported plots
├── tests/              # pytest unit tests on synthetic data
└── src/
    ├── data/           # fetching and cleaning
    ├── features/       # style features (braking, throttle, cornering, ...)
    └── models/         # performance models
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Pipeline

```bash
python -m src.data.fetch_jolpica          # raw data (see data/README.md)
python -m src.data.fetch_tracinginsights
python -m src.data.clean_jolpica          # tidy results, qualifying, drivers
python -m src.data.clean_laps             # lap table per season + clean-lap filter
python -m src.data.teammate_pairs         # teammate pairs per race + inclusion rules
python -m src.features.corner_style --season 2026   # braking, corner speed, throttle per corner (telemetry)
python -m pytest tests                    # unit tests
```

## Status

- [x] Topic and data presentation (13 Nov 2026)
- [x] Data fetching (Dec 2026; Abu Dhabi 2026 to add after 6 Dec)
- [x] Cleaning and teammate pairing (Dec 2026; tested on a 2023 sample, full run pending)
- [ ] Style feature extraction
- [ ] Modelling and evaluation
