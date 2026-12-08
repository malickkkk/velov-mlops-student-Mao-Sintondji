"""Summarize Locust CSV exports and generate the TP5 comparison chart."""

from __future__ import annotations

import argparse
import csv
import json
from math import ceil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

LEVELS = (10, 25, 50, 100, 150)
STAGES = (
    "dataframe_creation_ms",
    "feature_engineering_ms",
    "model_inference_ms",
    "response_building_ms",
    "postgres_persistence_ms",
    "total_ms",
)


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    return round(sorted(values)[ceil(len(values) * fraction) - 1], 3)


def load_run(path: Path, workers: int, users: int) -> dict[str, object]:
    with path.open(newline="", encoding="utf-8") as file:
        steady = [row for row in csv.DictReader(file) if row["steady"] == "1"]
    if not steady:
        raise ValueError(f"Aucune requête au palier dans {path}")

    successes = [row for row in steady if not row["error"]]
    latency = [float(row["latency_ms"]) for row in successes]
    outside_predict = [
        float(row["latency_ms"]) - float(row["total_ms"]) for row in successes
    ]
    failures = len(steady) - len(successes)
    fast = sum(value < 200 for value in latency)
    elapsed = max(float(row["elapsed_at_completion_s"]) for row in steady)

    row = {
        "configuration": "1 worker / 1 CPU" if workers == 1 else "2 workers / 2 CPUs",
        "workers": workers,
        "cpus": workers,
        "users": users,
        "requests": len(steady),
        "failures": failures,
        "error_rate_pct": round(100 * failures / len(steady), 4),
        "success_under_200ms": fast,
        "success_under_200ms_pct": round(100 * fast / len(successes), 4) if successes else None,
        "p50_ms": percentile(latency, 0.50),
        "p95_ms": percentile(latency, 0.95),
        "p99_ms": percentile(latency, 0.99),
        "p50_outside_predict_ms": percentile(outside_predict, 0.50),
        "p95_outside_predict_ms": percentile(outside_predict, 0.95),
        "observed_seconds": round(elapsed, 3),
        "requests_per_second": round(len(steady) / elapsed, 3),
        "slo_pass": bool(successes) and fast * 100 >= 95 * len(successes) and failures * 100 < len(steady),
    }
    for stage in STAGES:
        values = [float(result[stage]) for result in successes]
        row[f"p50_{stage}"] = percentile(values, 0.50)
        row[f"p95_{stage}"] = percentile(values, 0.95)
    return row


def write_chart(rows: list[dict[str, object]], output_path: Path) -> None:
    colors = {"1 worker / 1 CPU": "#1f77b4", "2 workers / 2 CPUs": "#ff7f0e"}
    figure, axes = plt.subplots(1, 3, figsize=(15, 4.5))

    for label, color in colors.items():
        config_rows = sorted(
            (row for row in rows if row["configuration"] == label),
            key=lambda row: int(row["users"]),
        )
        if not config_rows:
            continue
        users = [int(row["users"]) for row in config_rows]
        axes[0].plot(users, [row["p95_ms"] for row in config_rows], "o-", label=label, color=color)
        axes[1].plot(users, [float(row["error_rate_pct"]) for row in config_rows], "o-", label=label, color=color)
        axes[2].plot(
            users,
            [float(row["requests_per_second"]) for row in config_rows],
            "o-",
            label=label,
            color=color,
        )

    axes[0].axhline(200, color="red", linestyle="--", label="SLO 200 ms")
    axes[0].set(title="Latence p95", xlabel="Utilisateurs Locust", ylabel="Millisecondes")
    axes[1].axhline(1, color="red", linestyle="--", label="SLO 1 %")
    axes[1].set(title="Taux d'erreur", xlabel="Utilisateurs Locust", ylabel="Pourcentage")
    axes[2].set(title="Débit", xlabel="Utilisateurs Locust", ylabel="Requêtes / seconde")

    for axis in axes:
        axis.set_xticks(LEVELS)
        axis.grid(True, alpha=0.25)
        axis.legend()

    figure.suptitle("TP5 — charge API Vélo'v (POST /v1/predict)")
    figure.tight_layout()
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


def write_stage_chart(rows: list[dict[str, object]], output_path: Path) -> None:
    labels = {
        "dataframe_creation_ms": "Création du DataFrame",
        "feature_engineering_ms": "Calcul des features",
        "model_inference_ms": "Inférence",
        "response_building_ms": "Construction de la réponse",
        "postgres_persistence_ms": "Persistance PostgreSQL",
    }
    configurations = sorted({row["configuration"] for row in rows})
    figure, axes = plt.subplots(1, len(configurations), figsize=(6.5 * len(configurations), 4.5),
                                squeeze=False, sharey=True)
    for axis, config in zip(axes[0], configurations, strict=True):
        config_rows = sorted(
            (row for row in rows if row["configuration"] == config),
            key=lambda row: row["users"],
        )
        users = [row["users"] for row in config_rows]
        for stage, label in labels.items():
            axis.plot(users, [row[f"p95_{stage}"] for row in config_rows], "o-", label=label)
        axis.set(title=config, xlabel="Utilisateurs Locust", xticks=users, yscale="log")
        axis.grid(True, which="both", alpha=0.25)
    axes[0, 0].set_ylabel("p95 en millisecondes (échelle logarithmique)")
    handles, legend_labels = axes[0, -1].get_legend_handles_labels()
    figure.legend(handles, legend_labels, loc="lower center", ncol=3, frameon=False)
    figure.suptitle("TP5 — Durée des étapes de _predict")
    figure.tight_layout(rect=(0, 0.13, 1, 1))
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("benchmarks/tp5/results/raw"))
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks/tp5/results"))
    parser.add_argument("--max-workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    rows = [
        load_run(args.raw_dir / f"{workers}cpu_{workers}worker_{users}users_requests.csv", workers, users)
        for workers in range(1, args.max_workers + 1)
        for users in LEVELS
    ]
    args.output_dir.mkdir(parents=True, exist_ok=True)

    summary_path = args.output_dir / "summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    (args.output_dir / "summary.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_chart(rows, args.output_dir / "comparison.png")
    write_stage_chart(rows, args.output_dir / "stages.png")

    print(f"Summary: {summary_path}")
    print(f"Chart: {args.output_dir / 'comparison.png'}")
    print("SLO per run:")
    for row in rows:
        status = "PASS" if row["slo_pass"] else "FAIL"
        print(
            f"  {row['configuration']}, {row['users']} users: "
            f"p95={row['p95_ms']} ms, errors={row['error_rate_pct']:.4f}% -> {status}"
        )


if __name__ == "__main__":
    main()
