"""Compare une semaine servie au test du modèle et mesure l'erreur observée."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
from psycopg.rows import dict_row

from velov.api.main import load_model
from velov.features import FEATURES, add_features, make_training_frame
from velov.train import sha256_of, temporal_split

DRIFT_COLUMNS = ["temperature", "bikes_available", "occupancy_rate", "predicted_bikes", "is_raining"]


def load_predictions(
    db: str, version: str, week_start: pd.Timestamp | None,
) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    url = db.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url, row_factory=dict_row) as connection:
        if week_start is None:
            latest = connection.execute(
                "SELECT max(input_timestamp) AS latest FROM predictions WHERE model_version = %s",
                (version,),
            ).fetchone()["latest"]
            if latest is None:
                raise ValueError(f"Aucune prédiction pour le modèle {version}")
            end = pd.Timestamp(latest).tz_convert("UTC").floor("h") + pd.Timedelta(hours=1)
            week_start = end - pd.Timedelta(days=7)
        end = week_start + pd.Timedelta(days=7)
        rows = connection.execute(
            """
            SELECT DISTINCT ON (station_id, date_trunc('hour', input_timestamp))
                   station_id, input_timestamp AS timestamp, target_timestamp,
                   capacity, bikes_available, temperature, is_raining, predicted_bikes
            FROM predictions
            WHERE model_version = %s AND input_timestamp >= %s AND input_timestamp < %s
            ORDER BY station_id, date_trunc('hour', input_timestamp), created_at DESC, id DESC
            """,
            (version, week_start.to_pydatetime(), end.to_pydatetime()),
        ).fetchall()
    if not rows:
        raise ValueError(f"Aucune prédiction pour le modèle {version} dans cette semaine")
    frame = pd.DataFrame.from_records(rows)
    for column in ("timestamp", "target_timestamp"):
        frame[column] = pd.to_datetime(frame[column], utc=True)
    return frame, week_start, end


def actual_errors(predictions: pd.DataFrame, observed: pd.DataFrame) -> pd.DataFrame:
    truth = observed[["station_id", "timestamp", "bikes_available"]].rename(
        columns={"timestamp": "target_timestamp", "bikes_available": "actual_bikes"}
    )
    scored = predictions.merge(truth, on=["station_id", "target_timestamp"], validate="many_to_one")
    if scored.empty:
        raise ValueError("Aucune observation à H+1 ne correspond aux prédictions")
    scored["absolute_error_model"] = (scored["actual_bikes"] - scored["predicted_bikes"]).abs()
    scored["absolute_error_persistence"] = (scored["actual_bikes"] - scored["bikes_available"]).abs()
    return scored


def drift_report(reference: pd.DataFrame, current: pd.DataFrame, output: Path) -> list:
    from evidently import DataDefinition, Dataset, Report
    from evidently.metrics import ValueDrift

    definition = DataDefinition(
        numerical_columns=DRIFT_COLUMNS[:-1],
        categorical_columns=["is_raining"],
    )

    def dataset(frame: pd.DataFrame) -> Dataset:
        columns = frame[DRIFT_COLUMNS].copy()
        columns["is_raining"] = columns["is_raining"].astype(str)
        return Dataset.from_pandas(columns, data_definition=definition)

    snapshot = Report([ValueDrift(column=column) for column in DRIFT_COLUMNS]).run(
        current_data=dataset(current), reference_data=dataset(reference)
    )
    snapshot.save_html(str(output / "drift.html"))
    return snapshot.dict()["metrics"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--model-dir", type=Path, default=Path("models"))
    parser.add_argument("--data", type=Path, required=True, help="CSV exact utilisé pour entraîner l’artefact")
    parser.add_argument("--observations", type=Path, required=True, help="Observations servant de vérité terrain")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--week-start", help="Début explicite de la semaine (ISO 8601 UTC)")
    parser.add_argument("--max-ratio", type=float, default=1.0, help="Seuil MAE modèle / MAE persistance")
    args = parser.parse_args()
    if not args.db or not np.isfinite(args.max_ratio) or args.max_ratio <= 0:
        parser.error("DATABASE_URL (ou --db) et un seuil positif fini sont nécessaires")

    model, metadata = load_model(args.model_dir)
    if sha256_of(args.data) != metadata.get("data_sha256"):
        parser.error("Le fichier de référence ne correspond pas à l’empreinte du modèle servi")
    raw = pd.read_csv(args.data, parse_dates=["timestamp"])
    _, reference = temporal_split(make_training_frame(raw), metadata["training_params"]["test_days"])
    reference = reference.assign(predicted_bikes=np.round(
        np.clip(model.predict(reference[FEATURES]), 0, reference["capacity"].to_numpy()), 2
    ))

    observed = pd.read_csv(args.observations)
    observed["timestamp"] = pd.to_datetime(observed["timestamp"], utc=True)
    week_start = pd.to_datetime(args.week_start, utc=True) if args.week_start else None
    version = metadata["model_version"]
    predictions, start, end = load_predictions(args.db, version, week_start)
    scored = actual_errors(predictions, observed)
    errors = scored[["absolute_error_model", "absolute_error_persistence"]].mean()
    model_mae, persistence_mae = map(float, errors)
    ratio = model_mae / persistence_mae if persistence_mae > 0 else None
    alert = ratio >= args.max_ratio if ratio is not None else model_mae > 0

    args.out.mkdir(parents=True, exist_ok=True)
    drift = drift_report(reference, add_features(predictions), args.out)
    per_station = scored.groupby("station_id").agg(
        n=("actual_bikes", "size"),
        mae_model=("absolute_error_model", "mean"),
        mae_persistence=("absolute_error_persistence", "mean"),
    ).sort_values("mae_model", ascending=False)
    per_station.to_csv(args.out / "stations.csv")
    summary = {
        "model_version": version, "model_sha256": metadata["artifact"]["sha256"],
        "start": start.isoformat(), "end_exclusive": end.isoformat(),
        "reference_rows": len(reference), "predictions": len(predictions), "scored": len(scored),
        "mae_model": model_mae, "mae_persistence": persistence_mae, "mae_ratio": ratio,
        "max_ratio": args.max_ratio, "performance_alert": alert, "drift": drift,
    }
    output = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    (args.out / "summary.json").write_text(output, encoding="utf-8")
    print(output, end="")
    return int(alert)


if __name__ == "__main__":
    raise SystemExit(main())
