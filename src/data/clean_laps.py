"""Build one harmonised lap table per season, with the clean-lap filter.

Input:  data/raw/tracinginsights/<season>/<event>/<SESSION>/laps.parquet (+ session_info.json)
        data/interim/jolpica/*.parquet (from src.data.clean_jolpica)
Output: data/interim/laps/laps_<season>.parquet
        data/interim/laps/unmatched.csv   laps whose driver or event could not be matched to Jolpica

Each lap gets the Jolpica IDs (season, round, driver_id, constructor_id), so laps can be
joined to results, qualifying and teammate pairs. It also gets one boolean column per
reason a lap is not clean (prefix `f_`), and `is_clean` when none applies.

Clean-lap rule (docs/PROJECT_CONCEPT.md, 9.3): a clean lap is not an in/out lap, not under
safety car or virtual safety car, not deleted, not lap 1, and did not start less than
1.5 s behind another car. Added here, because they break the same assumptions:
  - laps in which the driver was shown a blue flag (being lapped, told to let a car by);
  - the two laps after a red flag (pit exit and standing restart, like lap 1);
  - laps under a red flag;
  - laps FastF1 marks as generated or inaccurate (timing not trustworthy);
  - laps slower than 110% of the session median for the same conditions (dry/wet),
    which catches incidents, damage and slow laps the flags miss;
  - laps with no time or no known compound.

Usage:
    python -m src.data.clean_laps [--seasons 2023 ...] [--traffic-gap 1.5]
"""
from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.common import PROJECT_ROOT, RAW_DIR, write_parquet_atomic

TI_DIR = RAW_DIR / "tracinginsights"
JOLPICA_DIR = PROJECT_ROOT / "data" / "interim" / "jolpica"
OUT_DIR = PROJECT_ROOT / "data" / "interim" / "laps"

SESSION_ORDER = ["FP1", "FP2", "FP3", "SQ", "S", "Q", "R"]
RACE_SESSIONS = {"R", "S"}
WET_COMPOUNDS = {"INTERMEDIATE", "WET"}
DRY_COMPOUNDS = {"SOFT", "MEDIUM", "HARD", "HYPERSOFT", "ULTRASOFT", "SUPERSOFT", "SUPERHARD"}

TRAFFIC_GAP_S = 1.5       # concept 9.3; 1 s and 2 s in robustness checks (9.10)
SLOW_LAP_FACTOR = 1.10    # slower than 110% of the session/condition median
RED_FLAG_RESTART_LAPS = 2 # laps excluded after a red flag (pit exit, standing restart)

# Track status codes (FastF1): 1 green, 2 yellow, 4 safety car, 5 red flag,
# 6 VSC deployed, 7 VSC ending. A lap's status lists every code seen during the lap.
SC_VSC = ("4", "6", "7")

RENAME = {
    "drv": "driver_code", "dNum": "car_number_ti", "team": "team_name", "time": "lap_time",
    "life": "tyre_life", "fresh": "fresh_tyre", "pos": "position", "status": "track_status",
    "lST": "lap_start_time", "lSD": "lap_start_date", "sesT": "lap_end_time", "pin": "pit_in_time", "pout": "pit_out_time",
    "del": "deleted", "delR": "deleted_reason", "ff1G": "generated", "iacc": "accurate",
    "pb": "personal_best", "vi1": "speed_i1", "vi2": "speed_i2", "vfl": "speed_fl", "vst": "speed_st",
    "wAT": "air_temp", "wTT": "track_temp", "wH": "humidity", "wP": "pressure", "wR": "rainfall",
    "wWD": "wind_direction", "wWS": "wind_speed",
}
KEEP_EXTRA = ["s1", "s2", "s3", "compound", "stint", "lap"]


def normalise(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return "".join(c for c in ascii_text.lower() if c.isalnum())


# ---------------------------------------------------------------- reading


def read_session(folder: Path) -> pd.DataFrame | None:
    path = folder / "laps.parquet"
    if not path.exists():
        return None
    df = pd.read_parquet(path)
    df = df.rename(columns=RENAME)
    keep = [c for c in list(RENAME.values()) + KEEP_EXTRA if c in df.columns]
    df = df[keep].copy()
    df["session"] = folder.name
    return df


def read_blue_flags(folder: Path) -> pd.DataFrame:
    """Blue flags shown to each car, from the race control messages (rcm.json).

    Returns one row per message: `time` (UTC, same clock as lap_start_date) and
    `car_number` (text, as in the lap table).
    """
    path = folder / "rcm.json"
    empty = pd.DataFrame({"time": pd.Series(dtype="datetime64[ns]"), "car_number": pd.Series(dtype=str)})
    if not path.exists():
        return empty
    rcm = json.loads(path.read_text())
    if "flag" not in rcm or "dNum" not in rcm:
        return empty
    msgs = pd.DataFrame({"time": rcm["time"], "flag": rcm["flag"], "car_number": rcm["dNum"]})
    msgs = msgs[(msgs["flag"] == "BLUE") & msgs["car_number"].notna() & (msgs["car_number"] != "None")]
    return pd.DataFrame({"time": pd.to_datetime(msgs["time"]), "car_number": msgs["car_number"].astype(str)})


def event_info(event_dir: Path) -> dict:
    """Name and race date of a TracingInsights weekend, from the race session_info."""
    info = {"event_slug": event_dir.name, "event_name": None, "race_date": None}
    for code in ["R", "S", "Q"]:
        f = event_dir / code / "session_info.json"
        if f.exists():
            si = json.loads(f.read_text()).get("session_info", {})
            info["event_name"] = si.get("Meeting", {}).get("Name")
            if code == "R" and si.get("StartDate"):
                info["race_date"] = pd.Timestamp(si["StartDate"][:10])
            break
    return info


def match_round(info: dict, races: pd.DataFrame) -> int | None:
    """Jolpica round of a weekend: same name, else race date within one day."""
    if info["event_name"]:
        same = races[races["race_name"].map(normalise) == normalise(info["event_name"])]
        if len(same) == 1:
            return int(same["round"].iloc[0])
    if info["race_date"] is not None:
        close = races[(races["date"] - info["race_date"]).abs() <= pd.Timedelta(days=1)]
        if len(close) == 1:
            return int(close["round"].iloc[0])
    return None


# ---------------------------------------------------------------- IDs


def attach_ids(laps: pd.DataFrame, season: int, rnd: int | None,
               results: pd.DataFrame, drivers: pd.DataFrame) -> pd.DataFrame:
    """Add driver_id and constructor_id.

    Drivers are matched on their three-letter code among the race entrants, then on
    car number, then on code among all drivers of the season (reserve drivers in FP1).
    The constructor comes from the race result; for drivers without one (FP1 reserves)
    it comes from the team name of a race entrant of the same weekend.
    """
    laps = laps.copy()
    laps["car_number"] = pd.to_numeric(laps["car_number_ti"], errors="coerce").astype("Int64")
    entrants = results[(results["season"] == season) & (results["round"] == rnd)]
    entrants = entrants.merge(drivers[["driver_id", "code"]], on="driver_id", how="left")

    by_code = entrants.dropna(subset=["code"]).drop_duplicates("code").set_index("code")["driver_id"]
    by_number = entrants.dropna(subset=["car_number"]).drop_duplicates("car_number")
    by_number = by_number.set_index(by_number["car_number"].astype(int))["driver_id"]
    season_codes = drivers.dropna(subset=["code"])
    season_codes = season_codes[season_codes["driver_id"].isin(results.loc[results["season"] == season, "driver_id"])]
    season_codes = season_codes.drop_duplicates("code", keep=False).set_index("code")["driver_id"]

    driver_id = laps["driver_code"].map(by_code)
    driver_id = driver_id.fillna(laps["car_number"].map(lambda n: by_number.get(int(n)) if pd.notna(n) else None))
    driver_id = driver_id.fillna(laps["driver_code"].map(season_codes))
    laps["driver_id"] = driver_id

    constructor = laps["driver_id"].map(entrants.set_index("driver_id")["constructor_id"])
    named = laps.loc[constructor.notna(), ["team_name"]].assign(constructor_id=constructor.dropna())
    team_map = named.drop_duplicates("team_name").set_index("team_name")["constructor_id"]
    laps["constructor_id"] = constructor.fillna(laps["team_name"].map(team_map))
    laps["race_entrant"] = laps["driver_id"].isin(entrants["driver_id"])
    return laps


# ---------------------------------------------------------------- flags


def cars_around(laps: pd.DataFrame) -> pd.DataFrame:
    """The cars just ahead of and just behind each driver on the line, at the start of a lap.

    Every lap end is a line crossing. Crossings at the end of an in-lap happen in the
    pit lane and are not traffic, so they are left out. Returns, per lap:
      gap_ahead      seconds since the last other car crossed the line
      car_ahead      that car's driver code
      car_ahead_lap  the lap that car had just completed
      gap_behind     seconds until the next other car crosses the line
    """
    crossings = laps.loc[laps["pit_in_time"].isna() & laps["lap_end_time"].notna(),
                         ["lap_end_time", "driver_code", "lap"]].sort_values("lap_end_time")
    times = crossings["lap_end_time"].to_numpy()
    who = crossings["driver_code"].to_numpy()
    their_lap = crossings["lap"].to_numpy()
    n = len(laps)
    out = {"gap_ahead": np.full(n, np.nan), "car_ahead": np.full(n, None, dtype=object),
           "car_ahead_lap": np.full(n, np.nan), "gap_behind": np.full(n, np.nan)}
    for k, (start, drv) in enumerate(zip(laps["lap_start_time"].to_numpy(), laps["driver_code"].to_numpy())):
        if np.isnan(start):
            continue
        idx = np.searchsorted(times, start, side="right") - 1
        while idx >= 0 and who[idx] == drv:  # skip the driver's own crossing
            idx -= 1
        if idx >= 0:
            out["gap_ahead"][k] = start - times[idx]
            out["car_ahead"][k] = who[idx]
            out["car_ahead_lap"][k] = their_lap[idx]
        nxt = np.searchsorted(times, start, side="right")
        while nxt < len(times) and who[nxt] == drv:
            nxt += 1
        if nxt < len(times):
            out["gap_behind"][k] = times[nxt] - start
    return pd.DataFrame(out, index=laps.index)


def gap_to_car_ahead(laps: pd.DataFrame) -> pd.Series:
    return cars_around(laps)["gap_ahead"]


def traffic_type(laps: pd.DataFrame, traffic_gap: float = TRAFFIC_GAP_S) -> pd.Series:
    """What kind of car the driver is stuck behind, when within `traffic_gap` seconds.

    The driver starts lap L having just completed lap L-1. Compared with the lap the car
    ahead had just completed:
      battle      same lap: racing for position
      backmarker  car ahead is a lap or more down: the driver is about to lap it
      faster_car  car ahead is a lap or more up: it has just lapped the driver
      none        no car within `traffic_gap`
    """
    close = laps["gap_ahead"] < traffic_gap
    diff = laps["car_ahead_lap"] - (laps["lap"] - 1)
    kind = np.select([close & (diff == 0), close & (diff < 0), close & (diff > 0)],
                     ["battle", "backmarker", "faster_car"], default="none")
    return pd.Series(kind, index=laps.index)


def blue_flag_laps(laps: pd.DataFrame, blue: pd.DataFrame | None) -> pd.Series:
    """True for laps during which the driver was shown a blue flag."""
    flagged = pd.Series(False, index=laps.index)
    if blue is None or blue.empty or "lap_start_date" not in laps:
        return flagged
    start = pd.to_datetime(laps["lap_start_date"], errors="coerce")
    end = start + pd.to_timedelta(laps["lap_end_time"] - laps["lap_start_time"], unit="s")
    numbers = laps["car_number_ti"].astype(str)
    for t, car in blue[["time", "car_number"]].itertuples(index=False):
        flagged |= (numbers == car) & (start <= t) & (t < end)
    return flagged


def add_flags(laps: pd.DataFrame, traffic_gap: float = TRAFFIC_GAP_S,
              blue: pd.DataFrame | None = None) -> pd.DataFrame:
    """One `f_` column per exclusion reason, computed per session.

    `blue` holds the blue flags of the session (see read_blue_flags); without it no lap
    is flagged for blue flags.
    """
    laps = laps.sort_values(["driver_code", "lap"]).copy()
    status = laps["track_status"].fillna("").astype(str)
    compound = laps["compound"].fillna("").astype(str).str.upper()
    is_race = laps["session"].isin(RACE_SESSIONS)

    laps["condition"] = np.where(compound.isin(WET_COMPOUNDS), "wet",
                                 np.where(compound.isin(DRY_COMPOUNDS), "dry", None))
    laps = laps.join(cars_around(laps))
    laps["traffic_type"] = traffic_type(laps, traffic_gap)

    red = status.str.contains("5")
    # laps within RED_FLAG_RESTART_LAPS after the driver's last red-flag lap
    last_red = laps["lap"].where(red).groupby(laps["driver_code"]).ffill()
    after_red = (laps["lap"] - last_red).between(1, RED_FLAG_RESTART_LAPS)

    laps["f_no_time"] = laps["lap_time"].isna()
    laps["f_unknown_compound"] = laps["condition"].isna()
    laps["f_lap1"] = is_race & (laps["lap"] == 1)
    laps["f_pit_in"] = laps["pit_in_time"].notna()
    laps["f_pit_out"] = laps["pit_out_time"].notna()
    laps["f_sc_vsc"] = status.str.contains("|".join(SC_VSC))
    laps["f_red_flag"] = red
    laps["f_red_restart"] = is_race & after_red
    laps["f_deleted"] = laps["deleted"].fillna(False).astype(bool)
    laps["f_generated"] = laps["generated"].fillna(False).astype(bool)
    laps["f_inaccurate"] = ~laps["accurate"].fillna(False).astype(bool)
    laps["f_traffic"] = laps["gap_ahead"] < traffic_gap
    laps["f_blue_flag"] = blue_flag_laps(laps, blue)

    flags = [c for c in laps.columns if c.startswith("f_")]
    candidate = ~laps[flags].any(axis=1)
    median = laps["lap_time"].where(candidate).groupby(laps["condition"]).transform("median")
    laps["f_slow"] = laps["lap_time"] > SLOW_LAP_FACTOR * median

    laps["is_clean"] = ~laps[[c for c in laps.columns if c.startswith("f_")]].any(axis=1)
    laps["f_yellow"] = status.str.contains("2")  # informative only, not an exclusion
    return laps


# ---------------------------------------------------------------- main


def clean_season(season: int, jolpica: dict[str, pd.DataFrame],
                 traffic_gap: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    races = jolpica["races"][jolpica["races"]["season"] == season]
    frames, unmatched = [], []
    for event_dir in sorted(p for p in (TI_DIR / str(season)).iterdir() if p.is_dir() and not p.name.startswith("_")):
        info = event_info(event_dir)
        rnd = match_round(info, races)
        for sdir in sorted(p for p in event_dir.iterdir() if p.is_dir()):
            laps = read_session(sdir)
            if laps is None or laps.empty:
                continue
            laps = add_flags(laps, traffic_gap, read_blue_flags(sdir))
            laps = attach_ids(laps, season, rnd, jolpica["results"], jolpica["drivers"])
            laps.insert(0, "season", season)
            laps.insert(1, "round", rnd)
            laps.insert(2, "event", info["event_name"] or event_dir.name)
            laps["round"] = laps["round"].astype("Int64")
            bad = laps["round"].isna() | laps["driver_id"].isna() | laps["constructor_id"].isna()
            if bad.any():
                unmatched.append(laps.loc[bad, ["season", "event", "session", "driver_code", "team_name"]]
                                 .drop_duplicates().assign(n_laps=bad.sum()))
            frames.append(laps)
    if not frames:
        return pd.DataFrame(), pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["session"] = pd.Categorical(out["session"], categories=SESSION_ORDER, ordered=True)
    out = out.sort_values(["round", "session", "driver_id", "lap"]).reset_index(drop=True)
    check_laps(out)
    return out, pd.concat(unmatched) if unmatched else pd.DataFrame()


def check_laps(laps: pd.DataFrame) -> None:
    """Data checks from the concept (9.11)."""
    key = ["season", "round", "session", "driver_code", "lap"]
    dup = laps.duplicated(key)
    if dup.any():
        raise ValueError(f"{dup.sum()} duplicated laps on {key}")
    clean = laps[laps["is_clean"]]
    implausible = clean[(clean["lap_time"] < 50) | (clean["lap_time"] > 200)]
    if len(implausible):
        raise ValueError(f"{len(implausible)} clean laps with implausible times (outside 50-200 s)")


def exclusion_summary(laps: pd.DataFrame) -> pd.DataFrame:
    """Share of race laps hit by each flag (one lap can have several)."""
    race = laps[laps["session"] == "R"]
    flags = [c for c in race.columns if c.startswith("f_")]
    summary = race[flags].mean().rename("share_of_race_laps").to_frame()
    summary.loc["is_clean"] = race["is_clean"].mean()
    return summary.round(3)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seasons", type=int, nargs="+", default=None)
    parser.add_argument("--traffic-gap", type=float, default=TRAFFIC_GAP_S)
    args = parser.parse_args()

    jolpica = {n: pd.read_parquet(JOLPICA_DIR / f"{n}.parquet") for n in ["races", "results", "drivers"]}
    seasons = args.seasons or sorted(int(p.name) for p in TI_DIR.glob("[0-9]*") if p.is_dir())
    unmatched_all = []
    for season in seasons:
        laps, unmatched = clean_season(season, jolpica, args.traffic_gap)
        if laps.empty:
            print(f"{season}: no TracingInsights data")
            continue
        write_parquet_atomic(OUT_DIR / f"laps_{season}.parquet", laps)
        race = laps[laps["session"] == "R"]
        print(f"{season}: {laps['round'].nunique()} weekends, {len(laps)} laps, "
              f"{len(race)} race laps, {race['is_clean'].mean():.1%} clean")
        print(exclusion_summary(laps).to_string())
        unmatched_all.append(unmatched)
    unmatched = pd.concat(unmatched_all) if unmatched_all else pd.DataFrame()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    unmatched.to_csv(OUT_DIR / "unmatched.csv", index=False)
    if len(unmatched):
        print(f"\n{len(unmatched)} driver-sessions not matched to Jolpica (see {OUT_DIR / 'unmatched.csv'}):")
        print(unmatched.to_string(index=False))


if __name__ == "__main__":
    main()
