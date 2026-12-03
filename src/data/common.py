"""Shared helpers for the data fetchers.

Every fetcher follows the same rules:
- polite: a rate limiter keeps requests under each API's published limits;
- robust: failed requests are retried with exponential back-off;
- resumable: an output that already exists is never fetched again,
  so a fetcher can be stopped and restarted at any time;
- atomic: files are written to a temporary name and renamed when complete,
  so an interrupted run never leaves a half-written file behind.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import time
from collections import deque
from pathlib import Path

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

# Seasons covered by the project (see docs/project_concept.pdf, section 9.2).
FIRST_SEASON = 2018
LAST_SEASON = 2026
SEASONS = list(range(FIRST_SEASON, LAST_SEASON + 1))

USER_AGENT = "f1-driving-style-research/0.1 (academic project)"
MIN_FREE_DISK_GB = 4.0


def get_logger(name: str, log_file: Path) -> logging.Logger:
    """Logger that writes to the console and to a log file."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
        for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_file)):
            handler.setFormatter(fmt)
            logger.addHandler(handler)
    return logger


class RateLimiter:
    """Sliding-window rate limiter.

    Guarantees (1) at least `min_interval` seconds between two requests and
    (2) at most `max_calls` requests in any window of `window` seconds.
    """

    def __init__(self, min_interval: float, max_calls: int, window: float):
        self.min_interval = min_interval
        self.max_calls = max_calls
        self.window = window
        self.calls: deque[float] = deque()

    def wait(self) -> None:
        now = time.monotonic()
        while self.calls and now - self.calls[0] > self.window:
            self.calls.popleft()
        if len(self.calls) >= self.max_calls:
            time.sleep(self.window - (now - self.calls[0]) + 0.5)
        if self.calls:
            gap = time.monotonic() - self.calls[-1]
            if gap < self.min_interval:
                time.sleep(self.min_interval - gap)
        self.calls.append(time.monotonic())


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def get_json(session: requests.Session, url: str, limiter: RateLimiter,
             logger: logging.Logger, params: dict | None = None,
             max_retries: int = 6, not_found_ok: bool = False):
    """GET a JSON document with rate limiting and exponential back-off.

    Retries on network errors, HTTP 429 (too many requests) and 5xx.
    Returns None for HTTP 404 when `not_found_ok` is True.
    """
    delay = 5.0
    for attempt in range(1, max_retries + 1):
        limiter.wait()
        try:
            resp = session.get(url, params=params, timeout=60)
        except requests.RequestException as exc:
            logger.warning("network error (%s) on %s, retry %d in %.0fs", exc, url, attempt, delay)
        else:
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 404 and not_found_ok:
                return None
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
                logger.warning("HTTP %d on %s, retry %d in %.0fs", resp.status_code, url, attempt, wait)
                time.sleep(wait)
                delay = min(delay * 2, 600)
                continue
            resp.raise_for_status()
        time.sleep(delay)
        delay = min(delay * 2, 600)
    raise RuntimeError(f"giving up on {url} after {max_retries} attempts")


def write_json_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False)
    os.replace(tmp, path)


def write_parquet_atomic(path: Path, df: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, path)


def free_disk_gb(path: Path = PROJECT_ROOT) -> float:
    return shutil.disk_usage(path).free / 1e9


def check_disk(logger: logging.Logger) -> None:
    """Stop cleanly instead of filling the disk."""
    free = free_disk_gb()
    if free < MIN_FREE_DISK_GB:
        logger.error("only %.1f GB free (minimum %.1f GB): stopping", free, MIN_FREE_DISK_GB)
        sys.exit(2)
