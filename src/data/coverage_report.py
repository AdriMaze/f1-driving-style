"""Summarise what was fetched: one row per season, event and session.

Reads the _DONE.json markers of the TracingInsights fetch and counts the files of
the Jolpica and OpenF1 fetches. Writes data/raw/coverage.csv and prints the gaps
(sessions with laps but missing or partial telemetry).

Usage:
    python -m src.data.coverage_report
"""
from __future__ import annotations

import json

import pandas as pd

from src.data.common import RAW_DIR
from src.data.fetch_tracinginsights import TELEMETRY_SESSIONS


def tracinginsights_coverage() -> pd.DataFrame:
    rows = []
    for done in sorted((RAW_DIR / "tracinginsights").glob("*/*/_DONE.json")):
        info = json.loads(done.read_text())
        for code, s in info["sessions"].items():
            rows.append({
                "season": info["season"], "event": info["event"], "session": code,
                "laps": s.get("laps", 0), "telemetry_laps": s.get("telemetry_laps", 0),
                "telemetry_rows": s.get("telemetry_rows", 0),
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    tel = df["session"].isin(TELEMETRY_SESSIONS)
    df["telemetry_share"] = (df["telemetry_laps"] / df["laps"].where(df["laps"] > 0)).where(tel).round(3)
    return df


def main() -> None:
    ti = tracinginsights_coverage()
    out = RAW_DIR / "coverage.csv"
    ti.to_csv(out, index=False)

    print("TracingInsights: weekends per season")
    print(ti.groupby("season")["event"].nunique().to_string())
    tel = ti[ti["session"].isin(TELEMETRY_SESSIONS)]
    print("\nTelemetry share of laps, by season and session")
    print(tel.pivot_table(index="season", columns="session", values="telemetry_share", aggfunc="mean").round(3).to_string())
    gaps = tel[tel["telemetry_share"].fillna(0) < 0.9]
    print(f"\nSessions with < 90% of laps covered by telemetry: {len(gaps)}")
    if len(gaps):
        print(gaps[["season", "event", "session", "laps", "telemetry_laps"]].to_string(index=False))

    jol = {p.name: sum(1 for _ in p.rglob("*.json")) for p in sorted((RAW_DIR / "jolpica").glob("[0-9]*"))}
    of1 = {p.name: sum(1 for d in p.iterdir() if d.is_dir()) for p in sorted((RAW_DIR / "openf1").glob("[0-9]*"))}
    print("\nJolpica pages per season:", jol)
    print("OpenF1 sessions per year:", of1)
    print(f"\nWritten {out}")


if __name__ == "__main__":
    main()
