"""Corner style features from telemetry: braking point, minimum speed, throttle pick-up.

For every lap and every braking zone (concept 9.5):
    brake_m     metres between the start of braking and the slowest point of the corner
                (larger = brakes earlier)
    v_min       minimum speed through the zone, km/h (larger = carries more speed)
    throttle_m  metres from the slowest point to full throttle (>= 99%)
                (smaller = back on the power sooner)

Braking zones come from the circuit's corner list (corners.json): corners whose apexes are
less than ZONE_MERGE_M apart are one zone (a chicane such as T1-2 is a single braking).
Zones the car takes flat out (throttle never below 99%) are kept but have no values.

Laps used:
    R, S    clean laps only (data/interim/laps, `is_clean`): same rule as for pace, so
            traffic and safety-car laps do not distort braking
    Q, SQ   push laps: no pit in/out, not deleted, within 102% of the driver's best lap
            of the session

Output:
    data/processed/corner_style_laps_<season>.parquet   one row per driver, lap and zone

Usage:
    python -m src.features.corner_style --season 2026 [--rounds 1 2 3]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.common import PROJECT_ROOT, RAW_DIR, write_parquet_atomic

TI_DIR = RAW_DIR / "tracinginsights"
INTERIM = PROJECT_ROOT / "data" / "interim"
PROCESSED = PROJECT_ROOT / "data" / "processed"

ZONE_MERGE_M = 150     # apexes closer than this form one braking zone
ZONE_MARGIN_M = 150    # search window around the zone's apexes for the slowest point
BRAKE_SEARCH_M = 400   # braking must start within this distance before the slowest point
FULL_THROTTLE = 99     # % (95% in a robustness check, concept 9.10)
QUALI_PUSH = 1.02      # quali laps within 102% of the driver's best count as push laps
SESSIONS = ["R", "Q", "S", "SQ"]


def braking_zones(corners: dict, merge_m: float = ZONE_MERGE_M) -> pd.DataFrame:
    """Group corners into braking zones. Returns zone name, first and last apex distance."""
    numbers = corners["CornerNumber"]
    letters = corners.get("CornerLetter") or [""] * len(numbers)
    dist = corners["Distance"]
    order = np.argsort(dist)
    zones, current = [], None
    for k in order:
        label = f"{numbers[k]}{letters[k] or ''}"
        if current and dist[k] - current["end"] < merge_m:
            current["end"] = dist[k]
            current["corners"].append(label)
        else:
            current = {"start": dist[k], "end": dist[k], "corners": [label]}
            zones.append(current)
    return pd.DataFrame({
        "zone": ["T" + (z["corners"][0] if len(z["corners"]) == 1 else f"{z['corners'][0]}-{z['corners'][-1]}")
                 for z in zones],
        "apex_start": [z["start"] for z in zones],
        "apex_end": [z["end"] for z in zones],
    })


def lap_features(lap: pd.DataFrame, zones: pd.DataFrame, full_throttle: float = FULL_THROTTLE) -> pd.DataFrame:
    """Braking point, minimum speed and throttle pick-up of one lap, per zone.

    `lap` needs distance (m), speed (km/h), brake (0/1) and throttle (%), sorted by distance.
    """
    d = lap["distance"].to_numpy(float)
    v = lap["speed"].to_numpy(float)
    b = lap["brake"].to_numpy(float) > 0
    th = lap["throttle"].to_numpy(float)
    rows = []
    prev_min = -np.inf  # slowest point of the previous zone: braking cannot start before it
    # each zone's search window stops halfway to its neighbours, so two corners never share
    # the same slowest point
    starts = list(zones["apex_start"]) + [np.inf]
    ends = [-np.inf] + list(zones["apex_end"])
    for k, z in enumerate(zones.itertuples(index=False)):
        lo = max(z.apex_start - ZONE_MARGIN_M, (ends[k] + z.apex_start) / 2)
        hi = min(z.apex_end + ZONE_MARGIN_M, (z.apex_end + starts[k + 1]) / 2)
        next_window = max(starts[k + 1] - ZONE_MARGIN_M, (z.apex_end + starts[k + 1]) / 2)
        out = {"zone": z.zone, "flat_out": False, "brake_m": np.nan, "v_min": np.nan, "throttle_m": np.nan}
        window = np.where((d >= lo) & (d <= hi))[0]
        if len(window) < 3:
            rows.append(out)
            continue
        if np.nanmin(th[window]) >= full_throttle and not b[window].any():
            out["flat_out"] = True
            rows.append(out)
            continue
        i = window[np.nanargmin(v[window])]
        out["v_min"] = v[i]
        # start of the last braking phase before the slowest point, after the previous corner
        lower = max(d[i] - BRAKE_SEARCH_M, prev_min)
        before = np.where((d < d[i]) & (d > lower))[0]
        braking = before[b[before]]
        if len(braking):
            j = braking[-1]
            while j - 1 >= 0 and b[j - 1] and d[j - 1] > lower:
                j -= 1
            out["brake_m"] = d[i] - d[j]
        after = np.where((d > d[i]) & (d < max(next_window, d[i])) & (th >= full_throttle))[0]
        if len(after):
            out["throttle_m"] = d[after[0]] - d[i]
        prev_min = d[i]
        rows.append(out)
    return pd.DataFrame(rows)


def selected_laps(laps: pd.DataFrame, session: str) -> pd.DataFrame:
    """Laps whose telemetry is used: clean race laps, or quali push laps."""
    s = laps[laps["session"] == session]
    if session in ("R", "S"):
        return s[s["is_clean"]]
    ok = ~(s["f_pit_in"] | s["f_pit_out"] | s["f_deleted"] | s["f_generated"] | s["f_no_time"])
    s = s[ok]
    best = s.groupby("driver_code")["lap_time"].transform("min")
    return s[s["lap_time"] <= QUALI_PUSH * best]


def session_features(event_dir: Path, session: str, laps: pd.DataFrame,
                     drivers: list[str] | None = None) -> pd.DataFrame:
    folder = event_dir / session
    tel_file, corners_file = folder / "telemetry.parquet", folder / "corners.json"
    if not tel_file.exists() or not corners_file.exists():
        return pd.DataFrame()
    zones = braking_zones(json.loads(corners_file.read_text()))
    chosen = selected_laps(laps, session)
    if drivers:
        chosen = chosen[chosen["driver_code"].isin(drivers)]
    if chosen.empty:
        return pd.DataFrame()
    tel = pd.read_parquet(tel_file, columns=["driver_folder", "lap", "distance", "speed", "brake", "throttle"])
    tel = tel[tel["driver_folder"].isin(chosen["driver_code"].unique())]
    frames = []
    for (drv, lap_no), lap_tel in tel.groupby(["driver_folder", "lap"]):
        meta = chosen[(chosen["driver_code"] == drv) & (chosen["lap"] == lap_no)]
        if meta.empty:
            continue
        f = lap_features(lap_tel.sort_values("distance"), zones)
        m = meta.iloc[0]
        f.insert(0, "lap", int(lap_no))
        f.insert(0, "driver_code", drv)
        f.insert(0, "driver_id", m["driver_id"])
        f.insert(0, "session", session)
        f.insert(0, "round", m["round"])
        f.insert(0, "season", m["season"])
        f["zone_order"] = range(len(f))
        f["lap_time"] = m["lap_time"]
        f["compound"] = m["compound"]
        frames.append(f)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def corner_medians(per_lap: pd.DataFrame) -> pd.DataFrame:
    """Median of each feature per driver, race, session and zone (inner median of concept eq. 3)."""
    key = ["season", "round", "session", "zone_order", "zone", "driver_id", "driver_code"]
    agg = per_lap.groupby(key).agg(laps=("lap", "nunique"), brake_m=("brake_m", "median"),
                                   v_min=("v_min", "median"), throttle_m=("throttle_m", "median"),
                                   flat_out=("flat_out", "mean"))
    return agg.reset_index()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--rounds", type=int, nargs="+", default=None)
    args = parser.parse_args()

    laps = pd.read_parquet(INTERIM / "laps" / f"laps_{args.season}.parquet")
    if args.rounds:
        laps = laps[laps["round"].isin(args.rounds)]
    slugs = {}
    for event_dir in (TI_DIR / str(args.season)).iterdir():
        f = event_dir / "R" / "session_info.json"
        if f.exists():
            slugs[json.loads(f.read_text())["session_info"]["Meeting"]["Name"]] = event_dir
    frames = []
    for (rnd, event), event_laps in laps.groupby(["round", "event"]):
        event_dir = slugs.get(event)
        if event_dir is None:
            continue
        for session in SESSIONS:
            f = session_features(event_dir, session, event_laps)
            if len(f):
                frames.append(f)
                print(f"{args.season} R{rnd:<2} {event:<26} {session:<2} "
                      f"{f['lap'].groupby(f['driver_code']).nunique().sum():>5} laps")
    out = pd.concat(frames, ignore_index=True)
    write_parquet_atomic(PROCESSED / f"corner_style_laps_{args.season}.parquet", out)
    print(f"written {len(out)} rows")


if __name__ == "__main__":
    main()
