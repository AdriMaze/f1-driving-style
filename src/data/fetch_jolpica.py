"""Fetch results, qualifying, sprints, pit stops and standings from Jolpica-F1.

Jolpica is the maintained successor of the Ergast API (same URLs and JSON).
Published limits for anonymous use: 4 requests/second and 500 requests/hour.

Output (raw API pages, unchanged):
    data/raw/jolpica/<season>/<endpoint>/page_<offset>.json
    data/raw/jolpica/<season>/pitstops/round_<rr>_page_<offset>.json
    data/raw/jolpica/driver_seasons/<driverId>/page_<offset>.json   (career seasons, for rookies)

Usage:
    python -m src.data.fetch_jolpica [--seasons 2018 2019 ...]
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from src.data.common import (RAW_DIR, SEASONS, RateLimiter, get_json, get_logger,
                             make_session, write_json_atomic)

BASE_URL = "https://api.jolpi.ca/ergast/f1"
OUT_DIR = RAW_DIR / "jolpica"
PAGE_SIZE = 100  # maximum page size allowed by the API

SEASON_ENDPOINTS = [
    "races",                 # calendar: round, circuit, date
    "results",               # grid, finishing position, status, points
    "qualifying",            # Q1/Q2/Q3 times
    "sprint",                # sprint results (2021 onward)
    "drivers",
    "constructors",
    "circuits",
    "driverstandings",       # end-of-season standings
    "constructorstandings",
]

logger = get_logger("jolpica", OUT_DIR / "fetch.log")
limiter = RateLimiter(min_interval=1.0, max_calls=450, window=3600)  # margin under 500/h and bursts
http = make_session()


def fetch_paginated(url: str, out_dir: Path, prefix: str = "page", refresh: bool = False) -> int:
    """Download every page of a paginated endpoint. Returns the number of records.

    refresh=True re-downloads pages that already exist (used for the running
    season, whose results grow after each race).
    """
    offset, total = 0, None
    while total is None or offset < total:
        path = out_dir / f"{prefix}_{offset:05d}.json"
        if path.exists() and not refresh:
            data = json.loads(path.read_text())
        else:
            data = get_json(http, url, limiter, logger, params={"limit": PAGE_SIZE, "offset": offset})
            write_json_atomic(path, data)
        total = int(data["MRData"]["total"])
        offset += PAGE_SIZE
    return total


def fetch_season(season: int) -> None:
    season_dir = OUT_DIR / str(season)
    running = season >= date.today().year  # current season: refresh season-level pages
    for endpoint in SEASON_ENDPOINTS:
        if endpoint == "sprint" and season < 2021:
            continue
        n = fetch_paginated(f"{BASE_URL}/{season}/{endpoint}.json", season_dir / endpoint, refresh=running)
        logger.info("%d %-21s %5d records", season, endpoint, n)

    # pit stops are only served per round
    races = json.loads((season_dir / "races" / "page_00000.json").read_text())
    # rounds not raced yet are skipped: an empty answer saved now would never be updated
    today = date.today().isoformat()
    rounds = [int(r["round"]) for r in races["MRData"]["RaceTable"]["Races"] if r["date"] < today]
    n_stops = 0
    for rnd in rounds:
        n_stops += fetch_paginated(f"{BASE_URL}/{season}/{rnd}/pitstops.json",
                                   season_dir / "pitstops", prefix=f"round_{rnd:02d}_page")
    logger.info("%d %-21s %5d records over %d rounds", season, "pitstops", n_stops, len(rounds))

    # every season each driver raced in, including before 2018: needed to flag rookies
    drivers = json.loads((season_dir / "drivers" / "page_00000.json").read_text())
    for drv in drivers["MRData"]["DriverTable"]["Drivers"]:
        driver_id = drv["driverId"]
        fetch_paginated(f"{BASE_URL}/drivers/{driver_id}/seasons.json",
                        OUT_DIR / "driver_seasons" / driver_id, refresh=running)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seasons", type=int, nargs="+", default=SEASONS)
    args = parser.parse_args()
    logger.info("Jolpica fetch started for seasons %s", args.seasons)
    for season in args.seasons:
        fetch_season(season)
    logger.info("Jolpica fetch finished")


if __name__ == "__main__":
    main()
