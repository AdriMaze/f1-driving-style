"""Build teammate pairs per race, with the inclusion rules of the concept (9.4).

Input:  data/interim/jolpica/*.parquet, data/interim/laps/laps_<season>.parquet
Output: data/interim/teammate_pairs.parquet
        data/interim/exclusions.csv   pair-races left out, by season and reason

One row per team, race and condition. A race with laps on both dry and wet tyres gives
one row per condition (each is its own pair observation). A race where the pair has no
clean lap at all still gets one row (condition 'none'), so every exclusion is counted.

Drivers are ordered by driver_id: `driver_i` < `driver_j`, so a pair enters once and a
teammate difference is always i minus j. Columns ending in _i / _j describe each driver.

Traffic exposure: traffic laps are left out of the pace comparison, but the share of a
driver's racing laps spent in traffic (and of which kind) is kept per driver, with the
difference between teammates (`traffic_share_diff`), to be used as a control.

Inclusion (`included`): both drivers have at least MIN_CLEAN_LAPS clean laps in that
condition, and at least half of that on odd and on even laps (sample split). Retirements
are kept when the threshold was reached. The counts are kept, so other thresholds
(5 and 15 in the sensitivity analysis) can be applied with `apply_inclusion`.

Usage:
    python -m src.data.teammate_pairs [--min-clean-laps 10]
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src.data.common import PROJECT_ROOT, write_parquet_atomic

INTERIM = PROJECT_ROOT / "data" / "interim"
MIN_CLEAN_LAPS = 10
WET_RACE_SHARE = 0.20  # a race is wet if >= 20% of its clean laps are on intermediate/wet tyres

# exclusion reasons, in the order they are checked
REASONS = ["not_two_drivers", "no_lap_data", "no_clean_laps", "too_few_clean_laps"]


def load_laps() -> pd.DataFrame:
    files = sorted((INTERIM / "laps").glob("laps_*.parquet"))
    if not files:
        raise SystemExit("no lap tables: run python -m src.data.clean_laps first")
    laps = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    return laps[laps["session"] == "R"]


def race_entries(results: pd.DataFrame, drivers: pd.DataFrame, races: pd.DataFrame) -> pd.DataFrame:
    """Race results with rookie and substitute flags."""
    df = results.merge(drivers[["driver_id", "code", "first_f1_season"]], on="driver_id", how="left")
    df["rookie"] = df["season"] == df["first_f1_season"]
    # substitute: started fewer than half of the team's races that season
    team_races = df.groupby(["season", "constructor_id"])["round"].transform("nunique")
    driver_races = df.groupby(["season", "constructor_id", "driver_id"])["round"].transform("nunique")
    df["substitute"] = driver_races < team_races / 2
    df["team_drivers_in_season"] = df.groupby(["season", "constructor_id"])["driver_id"].transform("nunique")
    return df.merge(races[["season", "round", "race_name", "circuit_id", "date"]], on=["season", "round"], how="left")


# Flags that make a lap unusable whatever the traffic: what is left are "racing laps",
# the laps a driver spent racing at green-flag speed, in clean air or not.
NOT_RACING = ["f_no_time", "f_unknown_compound", "f_lap1", "f_pit_in", "f_pit_out", "f_sc_vsc",
              "f_red_flag", "f_red_restart", "f_deleted", "f_generated", "f_inaccurate"]
TRAFFIC_COLS = ["racing_laps", "traffic_share", "battle_share", "backmarker_share",
                "faster_car_share", "blue_flag_laps"]


def clean_lap_counts(laps: pd.DataFrame) -> pd.DataFrame:
    """Per driver, race and condition: clean laps (total, odd, even) and traffic exposure.

    Traffic exposure is measured on racing laps (see NOT_RACING), so a driver who spent
    the race fighting other cars and one who ran in clean air can be told apart, even
    though traffic laps are left out of the pace comparison:
      traffic_share     share of racing laps started < 1.5 s behind another car
      battle_share      ... behind a car on the same lap (racing for position)
      backmarker_share  ... behind a lapped car
      faster_car_share  ... behind a car that has just lapped the driver
      blue_flag_laps    racing laps with a blue flag (being lapped)
    """
    key = ["season", "round", "driver_id", "condition"]
    clean = laps[laps["is_clean"]].assign(odd=lambda d: d["lap"] % 2 == 1)
    counts = clean.groupby(key).agg(clean_laps=("lap", "size"), clean_laps_odd=("odd", "sum"))
    counts["clean_laps_even"] = counts["clean_laps"] - counts["clean_laps_odd"]

    racing = laps[~laps[[c for c in NOT_RACING if c in laps]].any(axis=1)]
    kind = racing["traffic_type"]
    exposure = racing.assign(
        is_battle=kind == "battle", is_backmarker=kind == "backmarker",
        is_faster=kind == "faster_car").groupby(key).agg(
        racing_laps=("lap", "size"), traffic_share=("f_traffic", "mean"),
        battle_share=("is_battle", "mean"), backmarker_share=("is_backmarker", "mean"),
        faster_car_share=("is_faster", "mean"), blue_flag_laps=("f_blue_flag", "sum"))
    return counts.join(exposure, how="outer").reset_index()


def race_conditions(laps: pd.DataFrame) -> pd.DataFrame:
    """Per race: share of clean laps on wet tyres, wet flag, laps in the lap table."""
    clean = laps[laps["is_clean"]]
    wet = clean.groupby(["season", "round"])["condition"].apply(lambda c: (c == "wet").mean())
    out = wet.rename("wet_share").to_frame()
    out["wet_race"] = out["wet_share"] >= WET_RACE_SHARE
    has_laps = laps.groupby(["season", "round"]).size().rename("race_laps_in_data")
    return out.join(has_laps, how="outer").reset_index()


def quali_gap(quali: pd.DataFrame) -> pd.DataFrame:
    """Qualifying gap: best time of the last session (Q3, Q2, Q1) both drivers set a time in.

    gap = 100 * (t_i - t_j) / mean(t_i, t_j): negative when driver i is faster, and
    antisymmetric (swapping i and j flips the sign).
    """
    rows = []
    for (season, rnd, team), g in quali.groupby(["season", "round", "constructor_id"]):
        if len(g) != 2:
            continue
        a, b = sorted(g.to_dict("records"), key=lambda r: r["driver_id"])
        for session in ["q3", "q2", "q1"]:
            if pd.notna(a[session]) and pd.notna(b[session]):
                t_i, t_j = a[session], b[session]
                rows.append({"season": season, "round": rnd, "constructor_id": team,
                             "quali_session": session.upper(),
                             "quali_gap_pct": 100 * (t_i - t_j) / ((t_i + t_j) / 2)})
                break
    return pd.DataFrame(rows)


def build_pairs(entries: pd.DataFrame, counts: pd.DataFrame, conditions: pd.DataFrame,
                quali: pd.DataFrame, min_laps: int) -> pd.DataFrame:
    per_driver = ["code", "grid", "position", "classified", "status", "status_group",
                  "laps", "points", "rookie", "substitute"]
    rows = []
    for (season, rnd, team), g in entries.groupby(["season", "round", "constructor_id"]):
        base = {"season": season, "round": rnd, "constructor_id": team,
                "race_name": g["race_name"].iloc[0], "circuit_id": g["circuit_id"].iloc[0],
                "team_drivers_in_season": g["team_drivers_in_season"].iloc[0],
                "n_drivers": len(g)}
        if len(g) != 2:
            rows.append({**base, "condition": "none", "driver_i": g["driver_id"].min(),
                         "driver_j": None})
            continue
        a, b = sorted(g[["driver_id"] + per_driver].to_dict("records"), key=lambda r: r["driver_id"])
        for k, v in ((k, v) for k, v in a.items() if k != "driver_id"):
            base[f"{k}_i"] = v
        for k, v in ((k, v) for k, v in b.items() if k != "driver_id"):
            base[f"{k}_j"] = v
        base["driver_i"], base["driver_j"] = a["driver_id"], b["driver_id"]

        c = counts[(counts["season"] == season) & (counts["round"] == rnd)
                   & counts["driver_id"].isin([a["driver_id"], b["driver_id"]])]
        present = sorted(c["condition"].unique()) or ["none"]
        for cond in present:
            row = dict(base, condition=cond)
            for side, drv in (("i", a["driver_id"]), ("j", b["driver_id"])):
                cc = c[(c["driver_id"] == drv) & (c["condition"] == cond)]
                for col in ["clean_laps", "clean_laps_odd", "clean_laps_even"]:
                    row[f"{col}_{side}"] = int(cc[col].sum()) if len(cc) else 0
                for col in TRAFFIC_COLS:
                    row[f"{col}_{side}"] = cc[col].iloc[0] if len(cc) else np.nan
            rows.append(row)

    pairs = pd.DataFrame(rows)
    pairs = pairs.merge(conditions, on=["season", "round"], how="left")
    pairs = pairs.merge(quali, on=["season", "round", "constructor_id"], how="left")
    for col in [c for c in pairs.columns if c.startswith("clean_laps")]:
        pairs[col] = pairs[col].fillna(0).astype(int)
    # difference in traffic exposure (i minus j): > 0 when driver i spent more of the race in traffic
    for col in ["traffic_share", "battle_share", "backmarker_share"]:
        if f"{col}_i" in pairs:
            pairs[f"{col}_diff"] = pairs[f"{col}_i"] - pairs[f"{col}_j"]
    pairs["rookie_in_pair"] = pairs[["rookie_i", "rookie_j"]].fillna(False).any(axis=1)
    pairs["substitute_in_pair"] = pairs[["substitute_i", "substitute_j"]].fillna(False).any(axis=1)
    pairs["mechanical_dnf"] = (pairs[["status_group_i", "status_group_j"]] == "mechanical").any(axis=1)
    pairs["incident_dnf"] = (pairs[["status_group_i", "status_group_j"]] == "incident").any(axis=1)
    # any retirement, whatever the cause (Jolpica rarely gives the cause since 2023)
    pairs["dnf_in_pair"] = pairs[["status_group_i", "status_group_j"]].isin(
        ["retired", "mechanical", "incident"]).any(axis=1)
    pairs = apply_inclusion(pairs, min_laps)
    return pairs.sort_values(["season", "round", "constructor_id", "condition"]).reset_index(drop=True)


def apply_inclusion(pairs: pd.DataFrame, min_laps: int = MIN_CLEAN_LAPS) -> pd.DataFrame:
    """Set `exclusion_reason` (first rule that fails) and `included`."""
    pairs = pairs.copy()
    half = int(np.ceil(min_laps / 2))
    enough = np.ones(len(pairs), dtype=bool)
    for side in ("i", "j"):
        enough &= (pairs[f"clean_laps_{side}"] >= min_laps).to_numpy()
        enough &= (pairs[f"clean_laps_odd_{side}"] >= half).to_numpy()
        enough &= (pairs[f"clean_laps_even_{side}"] >= half).to_numpy()
    reason = np.select(
        [pairs["n_drivers"] != 2,
         pairs["race_laps_in_data"].fillna(0) == 0,
         pairs["condition"] == "none",
         ~enough],
        REASONS, default="")
    pairs["exclusion_reason"] = pd.Series(np.where(reason == "", None, reason), index=pairs.index, dtype=object)
    pairs["included"] = pairs["exclusion_reason"].isna()
    pairs["min_clean_laps"] = min_laps
    return pairs


def exclusion_report(pairs: pd.DataFrame) -> pd.DataFrame:
    table = pairs.assign(reason=pairs["exclusion_reason"].fillna("included"))
    return table.pivot_table(index="season", columns="reason", values="round",
                             aggfunc="size", fill_value=0)


def teammate_graph_components(pairs: pd.DataFrame) -> list[set[str]]:
    """Connected groups of drivers linked by included teammate pairs (assumption A6)."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j in pairs.loc[pairs["included"], ["driver_i", "driver_j"]].itertuples(index=False):
        parent[find(i)] = find(j)
    groups: dict[str, set[str]] = {}
    for d in list(parent):
        groups.setdefault(find(d), set()).add(d)
    return sorted(groups.values(), key=len, reverse=True)


def check_pairs(pairs: pd.DataFrame) -> None:
    two = pairs[pairs["n_drivers"] == 2]
    if (two["driver_i"] >= two["driver_j"]).any():
        raise ValueError("driver_i must sort before driver_j")
    key = ["season", "round", "constructor_id", "condition"]
    if pairs.duplicated(key).any():
        raise ValueError(f"duplicated pair rows on {key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-clean-laps", type=int, default=MIN_CLEAN_LAPS)
    args = parser.parse_args()

    j = {n: pd.read_parquet(INTERIM / "jolpica" / f"{n}.parquet")
         for n in ["races", "results", "drivers", "qualifying"]}
    laps = load_laps()
    seasons = sorted(laps["season"].unique())
    results = j["results"][j["results"]["season"].isin(seasons)]

    entries = race_entries(results, j["drivers"], j["races"])
    pairs = build_pairs(entries, clean_lap_counts(laps), race_conditions(laps),
                        quali_gap(j["qualifying"]), args.min_clean_laps)
    check_pairs(pairs)
    write_parquet_atomic(INTERIM / "teammate_pairs.parquet", pairs)

    report = exclusion_report(pairs)
    report.to_csv(INTERIM / "exclusions.csv")
    print(f"{len(pairs)} pair rows, {pairs['included'].sum()} included "
          f"(min {args.min_clean_laps} clean laps)\n")
    print(report.to_string())

    inc = pairs.loc[pairs["included"], "quali_gap_pct"].abs()
    exc = pairs.loc[~pairs["included"], "quali_gap_pct"].abs()
    print(f"\n|qualifying gap|, median: included {inc.median():.3f}%  excluded {exc.median():.3f}%"
          " (a large difference is a selection limit, concept 9.4)")
    comps = teammate_graph_components(pairs)
    print(f"teammate graph: {len(comps)} connected group(s), sizes {[len(c) for c in comps]}")


if __name__ == "__main__":
    main()
