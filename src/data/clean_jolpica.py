"""Turn the raw Jolpica API pages into tidy tables, one row per entity.

Output (data/interim/jolpica/):
    races.parquet       season, round, race_name, circuit_id, date
    results.parquet     one row per driver and race: grid, finish, status, points
    qualifying.parquet  one row per driver and race: Q1/Q2/Q3 in seconds
    sprint.parquet      same columns as results, sprint races (2021+)
    drivers.parquet     driver_id, code, number, name, first_f1_season

Usage:
    python -m src.data.clean_jolpica
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.common import PROJECT_ROOT, RAW_DIR, write_parquet_atomic

JOLPICA_DIR = RAW_DIR / "jolpica"
OUT_DIR = PROJECT_ROOT / "data" / "interim" / "jolpica"

# Jolpica status texts, grouped. Jolpica now reports most retirements as plain
# 'Retired', with no cause: those are 'retired' (cause unknown), not guessed.
FINISHED = {"Finished", "Lapped"}
RETIRED = {"Retired"}
INCIDENT = {"Accident", "Collision", "Collision damage", "Spun off", "Damage", "Puncture",
            "Debris", "Wheel", "Wheel nut", "Front wing", "Rear wing"}
OTHER = {"Disqualified", "Did not start", "Withdrew", "Did not qualify", "Excluded",
         "Not classified", "Illness", "Driver unwell"}


def status_group(status: str | None) -> str:
    """finished / retired (cause unknown) / mechanical / incident / other.

    '+1 Lap', '+2 Laps', ... are finishers. Most remaining causes are mechanical
    (Engine, Gearbox, Hydraulics, Brakes, Power Unit, ...), so that is the default.
    """
    if status is None or pd.isna(status):
        return "other"
    if status in FINISHED or status.startswith("+"):
        return "finished"
    if status in RETIRED:
        return "retired"
    if status in INCIDENT:
        return "incident"
    if status in OTHER:
        return "other"
    return "mechanical"


def lap_time_seconds(text: str | None) -> float:
    """'1:31.295' -> 91.295; missing -> NaN."""
    if not text or not isinstance(text, str):
        return np.nan
    minutes, _, seconds = text.rpartition(":")
    try:
        return (int(minutes) * 60 if minutes else 0) + float(seconds)
    except ValueError:
        return np.nan


def read_pages(folder: Path, table: str, key: str) -> list[dict]:
    """Records from every page of one endpoint, e.g. RaceTable -> Races."""
    records = []
    for page in sorted(folder.glob("page_*.json")):
        data = json.loads(page.read_text())["MRData"]
        records += data.get(table, {}).get(key, [])
    return records


def _int(value) -> float:
    try:
        return int(value)
    except (TypeError, ValueError):
        return np.nan


def races_table(seasons: list[Path]) -> pd.DataFrame:
    rows = []
    for sdir in seasons:
        for r in read_pages(sdir / "races", "RaceTable", "Races"):
            rows.append({"season": int(r["season"]), "round": int(r["round"]),
                         "race_name": r["raceName"], "circuit_id": r["Circuit"]["circuitId"],
                         "date": pd.Timestamp(r["date"])})
    return pd.DataFrame(rows).drop_duplicates(["season", "round"])


def results_table(seasons: list[Path], endpoint: str, key: str) -> pd.DataFrame:
    """Race or sprint results. A race can be split over two pages; rows are concatenated."""
    rows = []
    for sdir in seasons:
        for race in read_pages(sdir / endpoint, "RaceTable", "Races"):
            for res in race.get(key, []):
                status = res.get("status")
                rows.append({
                    "season": int(race["season"]), "round": int(race["round"]),
                    "driver_id": res["Driver"]["driverId"],
                    "constructor_id": res["Constructor"]["constructorId"],
                    "car_number": _int(res.get("number")),
                    "grid": _int(res.get("grid")),
                    "position": _int(res.get("position")),
                    "position_text": res.get("positionText"),
                    "classified": str(res.get("positionText", "")).isdigit(),
                    "laps": _int(res.get("laps")),
                    "status": status,
                    "status_group": status_group(status),
                    "points": float(res.get("points", 0)),
                })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # grid 0 means a pit-lane start
    df["pit_lane_start"] = df["grid"] == 0
    return df.drop_duplicates(["season", "round", "driver_id"])


def qualifying_table(seasons: list[Path]) -> pd.DataFrame:
    rows = []
    for sdir in seasons:
        for race in read_pages(sdir / "qualifying", "RaceTable", "Races"):
            for q in race.get("QualifyingResults", []):
                rows.append({
                    "season": int(race["season"]), "round": int(race["round"]),
                    "driver_id": q["Driver"]["driverId"],
                    "constructor_id": q["Constructor"]["constructorId"],
                    "quali_position": _int(q.get("position")),
                    "q1": lap_time_seconds(q.get("Q1")),
                    "q2": lap_time_seconds(q.get("Q2")),
                    "q3": lap_time_seconds(q.get("Q3")),
                })
    return pd.DataFrame(rows).drop_duplicates(["season", "round", "driver_id"])


def drivers_table(seasons: list[Path]) -> pd.DataFrame:
    rows = {}
    for sdir in seasons:
        for d in read_pages(sdir / "drivers", "DriverTable", "Drivers"):
            rows[d["driverId"]] = {
                "driver_id": d["driverId"], "code": d.get("code"),
                "permanent_number": _int(d.get("permanentNumber")),
                "given_name": d.get("givenName"), "family_name": d.get("familyName"),
                "date_of_birth": pd.Timestamp(d["dateOfBirth"]) if d.get("dateOfBirth") else pd.NaT,
            }
    df = pd.DataFrame(rows.values())
    # first season in F1, from the full career list (fetched per driver)
    first = {}
    for driver_id in df["driver_id"]:
        seasons_raced = read_pages(JOLPICA_DIR / "driver_seasons" / driver_id, "SeasonTable", "Seasons")
        if seasons_raced:
            first[driver_id] = min(int(s["season"]) for s in seasons_raced)
    df["first_f1_season"] = df["driver_id"].map(first).astype("Int64")
    return df.sort_values("driver_id").reset_index(drop=True)


def main() -> None:
    seasons = sorted(p for p in JOLPICA_DIR.glob("[0-9]*") if p.is_dir())
    tables = {
        "races": races_table(seasons),
        "results": results_table(seasons, "results", "Results"),
        "sprint": results_table(seasons, "sprint", "SprintResults"),
        "qualifying": qualifying_table(seasons),
        "drivers": drivers_table(seasons),
    }
    for name, df in tables.items():
        write_parquet_atomic(OUT_DIR / f"{name}.parquet", df)
        print(f"{name:<11} {len(df):>6} rows")
    missing = tables["drivers"]["first_f1_season"].isna().sum()
    if missing:
        print(f"warning: first F1 season unknown for {missing} drivers "
              "(re-run src.data.fetch_jolpica to download driver_seasons)")


if __name__ == "__main__":
    main()
