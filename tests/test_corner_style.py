"""Corner style features on synthetic telemetry with known answers (concept 9.11)."""
import numpy as np
import pandas as pd
import pytest

from src.features.corner_style import braking_zones, lap_features


def synthetic_lap(corners):
    """A 3 km lap sampled every 5 m. Each corner: (brake_start, slowest_point, full_throttle, v_min)."""
    d = np.arange(0, 3000, 5.0)
    speed = np.full_like(d, 300.0)
    brake = np.zeros_like(d)
    throttle = np.full_like(d, 100.0)
    for start, apex, full, vmin in corners:
        down = (d >= start) & (d <= apex)
        speed[down] = 300 - (300 - vmin) * (d[down] - start) / (apex - start)
        brake[down] = 1
        throttle[down] = 0
        up = (d > apex) & (d < full)
        speed[up] = vmin + (300 - vmin) * (d[up] - apex) / (full - apex) * 0.5
        throttle[up] = 60
    return pd.DataFrame({"distance": d, "speed": speed, "brake": brake, "throttle": throttle})


def test_braking_zones_merge_chicanes():
    corners = {"CornerNumber": [1, 2, 3, 4], "CornerLetter": ["", "", "", ""],
               "Distance": [500.0, 600.0, 1500.0, 2500.0]}
    zones = braking_zones(corners)
    assert zones["zone"].tolist() == ["T1-2", "T3", "T4"]


def test_lap_features_known_values():
    lap = synthetic_lap([(400, 500, 600, 80), (1400, 1500, 1550, 150)])
    zones = pd.DataFrame({"zone": ["T1", "T2", "T3"], "apex_start": [500.0, 1500.0, 2500.0],
                          "apex_end": [500.0, 1500.0, 2500.0]})
    f = lap_features(lap, zones).set_index("zone")
    assert f.loc["T1", "brake_m"] == pytest.approx(100)
    assert f.loc["T1", "v_min"] == pytest.approx(80)
    assert f.loc["T1", "throttle_m"] == pytest.approx(100)
    assert f.loc["T2", "brake_m"] == pytest.approx(100)
    assert f.loc["T2", "throttle_m"] == pytest.approx(50)
    assert f.loc["T3", "flat_out"] and np.isnan(f.loc["T3", "v_min"])


def test_braking_for_previous_corner_is_not_counted():
    # T2 is a lift without braking 150 m after T1: T1's braking must not be attributed to T2
    lap = synthetic_lap([(400, 500, 550, 80)])
    d = lap["distance"]
    lift = (d >= 650) & (d <= 750)
    lap.loc[lift, "throttle"] = 50
    lap.loc[(d >= 650) & (d <= 700), "speed"] = 250 - (d[(d >= 650) & (d <= 700)] - 650)
    zones = pd.DataFrame({"zone": ["T1", "T2"], "apex_start": [500.0, 700.0], "apex_end": [500.0, 700.0]})
    f = lap_features(lap, zones).set_index("zone")
    assert f.loc["T1", "brake_m"] == pytest.approx(100)
    assert np.isnan(f.loc["T2", "brake_m"])
