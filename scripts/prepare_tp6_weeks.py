"""Crée deux semaines synthétiques hors entraînement pour le TP6."""

import argparse
from pathlib import Path

import pandas as pd

from velov.data import simulate
from velov.features import LOCAL_TZ


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reference = pd.read_csv(args.reference, parse_dates=["timestamp"])
    capacity = reference.groupby("station_id")["capacity"].last().sort_index()
    next_day = reference["timestamp"].max().tz_convert(LOCAL_TZ).normalize() + pd.DateOffset(days=1)
    if list(capacity.index) != list(range(1, len(capacity) + 1)):
        parser.error("Le simulateur attend des identifiants de station consécutifs à partir de 1")

    normal = simulate(days=8, n_stations=len(capacity), start=next_day.date().isoformat(), seed=2026)
    original_capacity = normal["capacity"].copy()
    normal["capacity"] = normal["station_id"].map(capacity)
    normal["bikes_available"] = (
        normal["bikes_available"] / original_capacity * normal["capacity"]
    ).round().astype(int)
    cutoff = normal["timestamp"].min() + pd.Timedelta(days=7)
    normal = normal[normal["timestamp"] <= cutoff]
    cold = normal.assign(
        timestamp=normal["timestamp"] + pd.Timedelta(days=7),
        temperature=normal["temperature"] - 18,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    for name, week in [("normal", normal), ("froid", cold)]:
        week.to_csv(args.out / f"{name}-observations.csv", index=False)
        week[week["timestamp"] < week["timestamp"].max()].to_csv(
            args.out / f"{name}-replay.csv", index=False
        )


if __name__ == "__main__":
    main()
