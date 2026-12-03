"""Fetch race control messages, laps, stints, pit stops and weather from OpenF1.

OpenF1 covers 2023 onward. Historical data is free without an account;
free-tier limits are 3 requests/second and 30 requests/minute.

Output (raw API responses, unchanged):
    data/raw/openf1/<year>/meetings.json
    data/raw/openf1/<year>/sessions.json
    data/raw/openf1/<year>/<session_key>_<meeting>_<session>/<endpoint>.json

Usage:
    python -m src.data.fetch_openf1 [--years 2023 2024 ...]
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone

from src.data.common import (RAW_DIR, RateLimiter, get_json, get_logger, make_session,
                             write_json_atomic)

BASE_URL = "https://api.openf1.org/v1"
OUT_DIR = RAW_DIR / "openf1"
YEARS = [2023, 2024, 2025, 2026]

# race control is needed for every session (penalties can be given in any session);
# the heavier lap-level endpoints only for races and qualifying (incl. sprint formats)
ALL_SESSION_ENDPOINTS = ["race_control"]
COMPETITIVE_ENDPOINTS = ["drivers", "laps", "stints", "pit", "weather"]
COMPETITIVE_TYPES = {"Race", "Qualifying"}

logger = get_logger("openf1", OUT_DIR / "fetch.log")
limiter = RateLimiter(min_interval=0.4, max_calls=25, window=60)  # margin under 30/min
http = make_session()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def fetch_list(endpoint: str, params: dict, path, refresh: bool = False) -> list:
    """Fetch one endpoint; OpenF1 answers 404 when a query has no rows."""
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    data = get_json(http, f"{BASE_URL}/{endpoint}", limiter, logger, params=params, not_found_ok=True)
    data = data if isinstance(data, list) else []
    write_json_atomic(path, data)
    return data


def fetch_year(year: int) -> None:
    year_dir = OUT_DIR / str(year)
    running = year >= datetime.now(timezone.utc).year  # current season: refresh the index
    meetings = fetch_list("meetings", {"year": year}, year_dir / "meetings.json", refresh=running)
    sessions = fetch_list("sessions", {"year": year}, year_dir / "sessions.json", refresh=running)
    now = datetime.now(timezone.utc)
    names = {m["meeting_key"]: m.get("meeting_name", str(m["meeting_key"])) for m in meetings}

    kept = 0
    for s in sessions:
        meeting = names.get(s["meeting_key"], "")
        if s.get("is_cancelled") or "testing" in meeting.lower():
            continue
        if datetime.fromisoformat(s["date_end"]) > now:  # not run yet: fetch on a later run
            continue
        key = s["session_key"]
        s_dir = year_dir / f"{key}_{slug(meeting)}_{slug(s['session_name'])}"
        endpoints = list(ALL_SESSION_ENDPOINTS)
        if s.get("session_type") in COMPETITIVE_TYPES:
            endpoints += COMPETITIVE_ENDPOINTS
        counts = {ep: len(fetch_list(ep, {"session_key": key}, s_dir / f"{ep}.json")) for ep in endpoints}
        kept += 1
        logger.info("%d %-40s %s", year, s_dir.name, counts)
    logger.info("%d done: %d sessions", year, kept)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    args = parser.parse_args()
    logger.info("OpenF1 fetch started for years %s", args.years)
    for year in args.years:
        fetch_year(year)
    logger.info("OpenF1 fetch finished")


if __name__ == "__main__":
    main()
