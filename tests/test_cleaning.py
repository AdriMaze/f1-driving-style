"""Unit tests for the lap cleaning and teammate pairing, on small synthetic tables."""
import numpy as np
import pandas as pd
import pytest

from src.data.clean_jolpica import lap_time_seconds, status_group
from src.data.clean_laps import add_flags, blue_flag_laps, gap_to_car_ahead, match_round
from src.data.teammate_pairs import apply_inclusion, clean_lap_counts, quali_gap


def make_laps(driver: str, n: int, start: float = 0.0, base_time: float = 90.0, **overrides) -> pd.DataFrame:
    laps = pd.DataFrame({
        "driver_code": driver, "lap": np.arange(1, n + 1), "lap_time": base_time,
        "lap_start_time": start + base_time * np.arange(n),
        "lap_end_time": start + base_time * np.arange(1, n + 1),
        "pit_in_time": np.nan, "pit_out_time": np.nan, "track_status": "1",
        "compound": "MEDIUM", "deleted": False, "generated": False, "accurate": True,
        "session": "R",
    })
    for col, values in overrides.items():
        for lap, value in values.items():
            laps.loc[laps["lap"] == lap, col] = value
    return laps


def test_gap_to_car_ahead():
    a = make_laps("AAA", 5, start=0.0)
    b = make_laps("BBB", 5, start=1.0)  # one second behind AAA all race
    laps = pd.concat([a, b], ignore_index=True)
    gaps = gap_to_car_ahead(laps)
    assert gaps[laps["driver_code"] == "BBB"].iloc[1:].round(6).eq(1.0).all()
    # AAA leads: from lap 3 the last car on the line before it is BBB, 89 s earlier
    assert gaps[laps["driver_code"] == "AAA"].iloc[2:].round(6).eq(89.0).all()


def test_in_lap_crossing_is_not_traffic():
    a = make_laps("AAA", 5, start=0.0, pit_in_time={2: 170.0})
    b = make_laps("BBB", 5, start=1.0)
    laps = pd.concat([a, b], ignore_index=True)
    gaps = gap_to_car_ahead(laps)
    # BBB's lap 3 starts at 181: AAA crossed at 180 in the pit lane, so the car ahead is further back
    assert gaps[(laps["driver_code"] == "BBB") & (laps["lap"] == 3)].iloc[0] > 1.5


def test_flags():
    laps = make_laps(
        "AAA", 12, track_status={3: "14", 6: "15", 9: "2"},
        pit_in_time={4: 1.0}, pit_out_time={5: 1.0}, deleted={10: True},
        lap_time={11: 120.0},
    )
    out = add_flags(laps).set_index("lap")
    assert out.loc[1, "f_lap1"]
    assert out.loc[3, "f_sc_vsc"]
    assert out.loc[4, "f_pit_in"] and out.loc[5, "f_pit_out"]
    assert out.loc[6, "f_red_flag"]
    assert out.loc[7, "f_red_restart"] and out.loc[8, "f_red_restart"]
    assert out.loc[9, "f_yellow"] and out.loc[9, "is_clean"]  # yellow alone is not an exclusion
    assert out.loc[10, "f_deleted"]
    assert out.loc[11, "f_slow"]
    assert out.loc[2, "is_clean"] and out.loc[12, "is_clean"]
    assert out["is_clean"].sum() == 3  # laps 2, 9, 12


def test_traffic_flag_threshold():
    a = make_laps("AAA", 4, start=0.0)
    b = make_laps("BBB", 4, start=1.2)
    c = make_laps("CCC", 4, start=40.0)
    out = add_flags(pd.concat([a, b, c], ignore_index=True), traffic_gap=1.5)
    assert out.loc[out["driver_code"] == "BBB", "f_traffic"].iloc[1:].all()
    assert not out.loc[out["driver_code"] == "CCC", "f_traffic"].any()
    out = add_flags(pd.concat([a, b, c], ignore_index=True), traffic_gap=1.0)
    assert not out.loc[out["driver_code"] == "BBB", "f_traffic"].any()


def test_wet_condition():
    laps = make_laps("AAA", 4, compound={3: "INTERMEDIATE", 4: "UNKNOWN"})
    out = add_flags(laps).set_index("lap")
    assert out.loc[2, "condition"] == "dry" and out.loc[3, "condition"] == "wet"
    assert out.loc[4, "f_unknown_compound"]


def test_match_round():
    races = pd.DataFrame({"round": [1, 2], "race_name": ["São Paulo Grand Prix", "Bahrain Grand Prix"],
                          "date": pd.to_datetime(["2023-11-05", "2023-03-05"])})
    assert match_round({"event_name": "Sao Paulo Grand Prix", "race_date": None}, races) == 1
    assert match_round({"event_name": "Brazilian GP", "race_date": pd.Timestamp("2023-11-04")}, races) == 1
    assert match_round({"event_name": "Nowhere", "race_date": None}, races) is None


def test_status_group():
    assert status_group("Finished") == "finished"
    assert status_group("+2 Laps") == "finished"
    assert status_group("Engine") == "mechanical"
    assert status_group("Collision") == "incident"
    assert status_group("Retired") == "retired"
    assert status_group("Disqualified") == "other"


def test_lap_time_seconds():
    assert lap_time_seconds("1:31.295") == pytest.approx(91.295)
    assert np.isnan(lap_time_seconds(""))


def test_quali_gap_antisymmetric():
    q = pd.DataFrame({"season": 2023, "round": 1, "constructor_id": "x",
                      "driver_id": ["b_driver", "a_driver"],
                      "q1": [90.0, 90.5], "q2": [89.0, np.nan], "q3": [np.nan, np.nan]})
    gap = quali_gap(q).iloc[0]
    assert gap["quali_session"] == "Q1"  # a_driver had no Q2 time
    assert gap["quali_gap_pct"] == pytest.approx(100 * 0.5 / 90.25)  # a_driver (i) slower


def test_inclusion_rules():
    pairs = pd.DataFrame({
        "n_drivers": [2, 2, 2, 3], "race_laps_in_data": [50, 50, 50, 50],
        "condition": ["dry", "dry", "none", "dry"],
        "clean_laps_i": [12, 12, 0, 12], "clean_laps_odd_i": [6, 8, 0, 6], "clean_laps_even_i": [6, 4, 0, 6],
        "clean_laps_j": [10, 12, 0, 12], "clean_laps_odd_j": [5, 6, 0, 6], "clean_laps_even_j": [5, 6, 0, 6],
    })
    out = apply_inclusion(pairs, 10)
    assert out["exclusion_reason"].tolist() == [None, "too_few_clean_laps", "no_clean_laps", "not_two_drivers"]
    assert apply_inclusion(pairs, 5)["included"].tolist() == [True, True, False, False]


def test_traffic_type():
    a = make_laps("AAA", 6, start=0.0)          # crosses the line at 90, 180, 270, ...
    b = make_laps("BBB", 6, start=1.0)          # always 1 s behind AAA, same lap
    bbb = add_flags(pd.concat([a, b], ignore_index=True)).query("driver_code == 'BBB'").set_index("lap")
    assert (bbb.loc[2:, "traffic_type"] == "battle").all()
    assert (bbb.loc[2:, "car_ahead"] == "AAA").all()

    # CCC (179 s laps) finishes lap 1 at 179; AAA finishes lap 2 at 180, 1 s behind a lapped car
    c = make_laps("CCC", 3, base_time=179.0)
    out = add_flags(pd.concat([a, c], ignore_index=True)).set_index(["driver_code", "lap"])
    assert out.loc[("AAA", 3), "traffic_type"] == "backmarker"

    # DDD (181 s laps) finishes lap 1 at 181, 1 s after AAA has finished lap 2: AAA has lapped it
    d = make_laps("DDD", 3, base_time=181.0)
    out = add_flags(pd.concat([a, d], ignore_index=True)).set_index(["driver_code", "lap"])
    assert out.loc[("DDD", 2), "traffic_type"] == "faster_car"


def test_blue_flag_laps():
    laps = make_laps("AAA", 3).assign(
        car_number_ti="23",
        lap_start_date=pd.to_datetime("2026-05-24 20:00:00") + pd.to_timedelta(90 * np.arange(3), unit="s"))
    blue = pd.DataFrame({"time": pd.to_datetime(["2026-05-24 20:01:40", "2026-05-24 20:01:40"]),
                         "car_number": ["23", "77"]})
    assert blue_flag_laps(laps, blue).tolist() == [False, True, False]
    out = add_flags(laps, blue=blue).set_index("lap")
    assert out.loc[2, "f_blue_flag"] and not out.loc[2, "is_clean"]


def test_traffic_exposure():
    a = make_laps("AAA", 6, start=0.0)
    b = make_laps("BBB", 6, start=1.0)
    laps = add_flags(pd.concat([a, b], ignore_index=True)).assign(
        season=2026, round=1, driver_id=lambda d: d["driver_code"].str.lower())
    exp = clean_lap_counts(laps).set_index("driver_id")
    # laps 2-6 are racing laps (lap 1 is not); BBB is always 1 s behind AAA
    assert exp.loc["bbb", "racing_laps"] == 5
    assert exp.loc["bbb", "traffic_share"] == 1.0 and exp.loc["bbb", "battle_share"] == 1.0
    assert exp.loc["aaa", "traffic_share"] == 0.0

