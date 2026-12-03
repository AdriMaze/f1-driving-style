"""Fetch lap times and per-lap telemetry from the TracingInsights GitHub repositories.

TracingInsights publishes one public repository per season
(github.com/TracingInsights/<season>), extracted from the F1 live timing feed
with FastF1. It replaces direct FastF1 downloads, which since 2026 require an
F1 TV subscription.

The repositories are large (15-21 GB per season, mostly telemetry JSON and team
radio), so we never clone them fully. For each race weekend we:
  1. make a shallow, blob-less clone (directory structure only, ~2 MB);
  2. use git sparse-checkout to download only the files we need:
       - every session: session-level files (*.json) and each driver's laptimes.json
       - Race, Qualifying, Sprint, Sprint Qualifying: per-lap telemetry (<lap>_tel.json)
  3. convert the JSON to Parquet (one laps table and one telemetry table per session);
  4. delete the clone, so disk use stays at one weekend at a time.

Output:
    data/raw/tracinginsights/<season>/<event_slug>/<SESSION>/laps.parquet
    data/raw/tracinginsights/<season>/<event_slug>/<SESSION>/telemetry.parquet   (R, Q, S, SQ)
    data/raw/tracinginsights/<season>/<event_slug>/<SESSION>/<name>.json        (session files, unchanged)
    data/raw/tracinginsights/<season>/<event_slug>/_DONE.json                   (completion marker)

Usage:
    python -m src.data.fetch_tracinginsights [--seasons 2018 ...] [--events "Bahrain Grand Prix" ...]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import time
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa

from src.data.common import (RAW_DIR, SEASONS, check_disk, get_logger, write_json_atomic,
                             write_parquet_atomic)

REPO_URL = "https://github.com/TracingInsights/{season}.git"
OUT_DIR = RAW_DIR / "tracinginsights"
WORK_DIR = OUT_DIR / "_work"  # temporary clones, deleted after each weekend

TELEMETRY_SESSIONS = {"R", "Q", "S", "SQ"}

# Columns computed by TracingInsights (smoothed accelerations, normalised distance),
# not measured by the car. They can be recomputed from the raw columns and would
# otherwise double the storage, so they are not kept.
DERIVED_TELEMETRY = ["acc_x", "acc_y", "acc_z", "rel_distance"]

logger = get_logger("tracinginsights", OUT_DIR / "fetch.log")


def session_code(folder: str, season: int) -> str | None:
    """Map a TracingInsights session folder name to a standard session code.

    'Sprint Qualifying' meant the sprint *race* in 2021 and the sprint
    *qualifying* from 2024 on ('Sprint Shootout' in 2023). In 2022 there was no
    sprint qualifying: that folder is a copy of 'Sprint' and is skipped.
    """
    if folder == "Sprint Qualifying" and season == 2022:
        return None
    mapping = {
        "Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3",
        "Qualifying": "Q", "Race": "R", "Sprint": "S", "Sprint Shootout": "SQ",
        "Sprint Qualifying": "S" if season == 2021 else "SQ",
    }
    return mapping.get(folder)


def slug(text: str) -> str:
    """'São Paulo Grand Prix' -> 'sao_paulo_grand_prix' (accents removed, ASCII only)."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")


def git(*args: str, cwd: Path | None = None, stdin: str | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, input=stdin, text=True,
                            capture_output=True, check=True)
    return result.stdout


def shallow_clone(season: int) -> Path:
    """Blob-less, depth-1 clone: directory tree only, no file contents yet."""
    dest = WORK_DIR / str(season)
    shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    git("clone", "--quiet", "--filter=blob:none", "--no-checkout", "--depth", "1", "--sparse",
        REPO_URL.format(season=season), str(dest))
    return dest


def list_sessions(repo: Path) -> dict[str, list[str]]:
    """Return {event: [session folders]} for every event that has a Race."""
    # -z: NUL-separated raw names; without it git escapes non-ASCII names ("S\\303\\243o Paulo")
    paths = [p for p in git("ls-tree", "-r", "-z", "--name-only", "HEAD", cwd=repo).split("\0") if p]
    events: dict[str, set[str]] = {}
    for p in paths:
        parts = p.split("/")
        if len(parts) >= 3:
            events.setdefault(parts[0], set()).add(parts[1])
    return {e: sorted(s) for e, s in sorted(events.items()) if "Race" in s}


def sparse_patterns(event: str, folders: list[str], season: int) -> list[str]:
    patterns = []
    for folder in folders:
        code = session_code(folder, season)
        if code is None:
            continue
        base = f"/{event}/{folder}"
        patterns += [f"{base}/*.json", f"{base}/*/laptimes.json"]
        if code in TELEMETRY_SESSIONS:
            patterns.append(f"{base}/*/*_tel.json")
    return patterns


def clean_values(values: list) -> list:
    """The source writes missing values as the text 'None': turn them into real nulls."""
    return [None if v == "None" else v for v in values]


def to_frame(columns: dict, issues: list | None = None, source: str = "") -> pd.DataFrame:
    """Build a DataFrame from a dict of lists, nulls cleaned.

    A few source files contain a list whose length differs from the others
    (one field written for fewer samples). The table keeps the columns that have
    the most common length; the odd columns are left out and recorded in `issues`.
    """
    lists = {k: clean_values(v) for k, v in columns.items() if isinstance(v, list)}
    lengths = [len(v) for v in lists.values()]
    if lengths and len(set(lengths)) > 1:
        n_rows = Counter(lengths).most_common(1)[0][0]
        odd = {k: len(v) for k, v in lists.items() if len(v) != n_rows}
        if issues is not None:
            issues.append({"file": source, "rows": n_rows, "dropped_columns": odd})
        lists = {k: v for k, v in lists.items() if len(v) == n_rows}
    return pd.DataFrame(lists)


def make_arrow_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Columns mixing types (e.g. numbers and text) are stored as text, losslessly."""
    for col in df.columns:
        if df[col].dtype == object:
            try:
                pa.array(df[col])
            except (pa.ArrowInvalid, pa.ArrowTypeError):
                df[col] = df[col].map(lambda v: None if v is None else str(v))
    return df


def compact_telemetry(df: pd.DataFrame) -> pd.DataFrame:
    """Drop derived columns and store numbers in 32-bit floats / small integers.

    float32 keeps ~7 significant digits: errors below 0.01 ms on time and 1 mm on
    distance, far under the sensor resolution (~10 m between samples at 300 km/h).
    """
    df = df.drop(columns=[c for c in DERIVED_TELEMETRY if c in df.columns])
    for col in df.columns:
        if df[col].dtype == object:  # numbers mixed with nulls arrive as objects
            values = df[col].dropna()
            if len(values) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
                df[col] = pd.to_numeric(df[col])
        if pd.api.types.is_float_dtype(df[col]):
            df[col] = df[col].astype("float32")
        elif pd.api.types.is_integer_dtype(df[col]):
            df[col] = pd.to_numeric(df[col], downcast="integer")
    return df


def convert_session(src: Path, dest: Path, code: str) -> dict:
    """Convert one session folder from JSON to Parquet. Returns row counts."""
    dest.mkdir(parents=True, exist_ok=True)
    for f in src.glob("*.json"):  # small session-level files are kept as they are
        shutil.copy2(f, dest / f.name)

    lap_frames, tel_frames = [], []
    issues: list = []
    for driver_dir in sorted(p for p in src.iterdir() if p.is_dir()):
        driver = driver_dir.name
        lap_file = driver_dir / "laptimes.json"
        if lap_file.exists():
            df = to_frame(json.loads(lap_file.read_text()), issues, f"{driver}/laptimes.json")
            df.insert(0, "driver_folder", driver)
            lap_frames.append(df)
        if code in TELEMETRY_SESSIONS:
            for tel_file in driver_dir.glob("*_tel.json"):
                lap_no = int(tel_file.name.split("_")[0])
                raw = json.loads(tel_file.read_text())
                df = to_frame(raw.get("tel", raw), issues, f"{driver}/{tel_file.name}")
                df.insert(0, "lap", lap_no)
                df.insert(0, "driver_folder", driver)
                tel_frames.append(df)

    counts = {}
    if issues:
        counts["issues"] = issues
    if lap_frames:
        laps = make_arrow_safe(pd.concat(lap_frames, ignore_index=True))
        write_parquet_atomic(dest / "laps.parquet", laps)
        counts["laps"] = len(laps)
    if tel_frames:
        tel = pd.concat(tel_frames, ignore_index=True).sort_values(["driver_folder", "lap"], kind="stable")
        tel = make_arrow_safe(compact_telemetry(tel))
        write_parquet_atomic(dest / "telemetry.parquet", tel)
        counts["telemetry_rows"] = len(tel)
        counts["telemetry_laps"] = len(tel_frames)
    return counts


def fetch_event(season: int, event: str, folders: list[str]) -> None:
    out = OUT_DIR / str(season) / slug(event)
    if (out / "_DONE.json").exists():
        return
    check_disk(logger)
    started = time.time()

    repo = shallow_clone(season)
    try:
        git("sparse-checkout", "set", "--no-cone", "--stdin", cwd=repo,
            stdin="\n".join(sparse_patterns(event, folders, season)) + "\n")
        git("checkout", "--quiet", "HEAD", cwd=repo)  # downloads only the selected files

        summary = {"season": season, "event": event, "sessions": {}}
        for folder in folders:
            code = session_code(folder, season)
            src = repo / event / folder
            if code is None or not src.exists():
                continue
            counts = convert_session(src, out / code, code)
            summary["sessions"][code] = {"source_folder": folder, **counts}
        if not summary["sessions"]:  # nothing matched: do not mark the weekend as done
            raise RuntimeError("no session folder found after checkout")
        summary["seconds"] = round(time.time() - started, 1)
        write_json_atomic(out / "_DONE.json", summary)
        logger.info("%d %-28s %s (%.0fs)", season, event,
                    {k: v.get("laps", 0) for k, v in summary["sessions"].items()}, summary["seconds"])
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def fetch_season(season: int, only_events: list[str] | None = None) -> None:
    repo = shallow_clone(season)
    try:
        events = list_sessions(repo)
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    logger.info("%d: %d race weekends found", season, len(events))
    for event, folders in events.items():
        if only_events and event not in only_events:
            continue
        try:
            fetch_event(season, event, folders)
        except subprocess.CalledProcessError as exc:
            logger.error("%d %s: git failed (%s), will be retried on next run", season, event,
                         exc.stderr.strip()[:300])
        except Exception as exc:  # keep going; the event has no _DONE marker and is retried later
            logger.exception("%d %s: failed (%s)", season, event, exc)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seasons", type=int, nargs="+", default=SEASONS)
    parser.add_argument("--events", nargs="+", default=None)
    args = parser.parse_args()
    logger.info("TracingInsights fetch started for seasons %s", args.seasons)
    for season in args.seasons:
        fetch_season(season, args.events)
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    logger.info("TracingInsights fetch finished")


if __name__ == "__main__":
    main()
