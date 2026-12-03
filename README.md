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
| [FastF1](https://docs.fastf1.dev) | 2018 onward | Lap/sector times, telemetry, tyres, weather (core source) | `data/raw/fastf1/` |
| [Jolpica-F1](https://github.com/jolpica/jolpica-f1) | 1950 onward | Results, standings, pit stops, teammate pairing | `data/raw/jolpica/` |
| [OpenF1](https://openf1.org) | 2023 onward | Cross-check for recent seasons, race control and penalties | `data/raw/openf1/` |
| [TracingInsights 2026](https://github.com/TracingInsights/2026) | 2026 | Session telemetry for the 2026 stress test | `data/raw/tracinginsights/` |

Data files are **not committed** to git. See [data/README.md](data/README.md).

## Project structure

```
├── data/
│   ├── raw/            # untouched downloads, one sub-folder per source
│   ├── interim/        # cleaned / merged, not yet model-ready
│   ├── processed/      # final feature tables used for modelling
│   └── cache/          # FastF1 HTTP cache
├── docs/               # presentation and project concept
├── notebooks/          # exploration and analysis notebooks
├── reports/figures/    # exported plots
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

## Status

- [x] Topic and data presentation (13 Nov 2026)
- [ ] Data fetching
- [ ] Cleaning and teammate pairing
- [ ] Style feature extraction
- [ ] Modelling and evaluation
