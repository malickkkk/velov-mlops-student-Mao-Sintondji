"""Summarize Locust CSV exports and generate the TP5 comparison chart."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

EXPECTED_RUNS = {
    f"{config}_{users}users"
    for config in ("1cpu_1worker", "2cpu_2workers")
    for users in (10, 25, 50, 100, 150)
}


def load_run(prefix: Path) -> dict[str, object]:
    stats_path = prefix.with_name(f"{prefix.name}_stats.csv")
    if not stats_path.is_file():
        raise FileNotFoundError(f"Locust stats CSV missing: {stats_path}")

    with stats_path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    row = next(
        (
            item
            for item in rows
            if item.get("Type") == "POST" and item.get("Name") == "/v1/predict"
        ),
        None,
    )
    if row is None:
        raise ValueError(f"No /v1/predict stats row in {stats_path}")

    request_count = int(row["Request Count"])
    if request_count == 0:
        raise ValueError(f"No requests recorded in {stats_path}")

    failure_count = int(row["Failure Count"])
    workers = 1 if prefix.name.startswith("1cpu_1worker") else 2
    cpus = workers
    users = int(prefix.name.rsplit("_", 1)[1].removesuffix("users"))
    error_rate = failure_count / request_count
    p95_ms = float(row["95%"])

    return {
        "configuration": "1 worker / 1 CPU" if workers == 1 else "2 workers / 2 CPUs",
        "workers": workers,
        "cpus": cpus,
        "users": users,
        "requests": request_count,
        "failures": failure_count,
        "error_rate_pct": round(error_rate * 100, 4),
        "p50_ms": float(row["50%"]),
        "p95_ms": p95_ms,
        "p99_ms": float(row["99%"]),
        "requests_per_second": float(row["Requests/s"]),
        "slo_pass": p95_ms < 200 and error_rate < 0.01,
    }


def write_chart(rows: list[dict[str, object]], output_path: Path) -> None:
    colors = {"1 worker / 1 CPU": "#1f77b4", "2 workers / 2 CPUs": "#ff7f0e"}
    figure, axes = plt.subplots(1, 3, figsize=(15, 4.5))

    for label, color in colors.items():
        config_rows = sorted(
            (row for row in rows if row["configuration"] == label),
            key=lambda row: int(row["users"]),
        )
        users = [int(row["users"]) for row in config_rows]
        axes[0].plot(users, [float(row["p95_ms"]) for row in config_rows], "o-", label=label, color=color)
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
        axis.grid(True, alpha=0.25)
        axis.legend()

    figure.suptitle("TP5 — charge API Vélo'v (POST /v1/predict)")
    figure.tight_layout()
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("benchmarks/tp5/results/raw"))
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks/tp5/results"))
    args = parser.parse_args()

    prefixes = sorted(
        path.name.removesuffix("_stats.csv")
        for path in args.raw_dir.glob("*_stats.csv")
    )
    missing = EXPECTED_RUNS - set(prefixes)
    if missing:
        raise FileNotFoundError(f"Benchmark runs missing: {', '.join(sorted(missing))}")

    rows = [load_run(args.raw_dir / prefix) for prefix in sorted(EXPECTED_RUNS)]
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

    print(f"Summary: {summary_path}")
    print(f"Chart: {args.output_dir / 'comparison.png'}")
    print("SLO per run:")
    for row in rows:
        status = "PASS" if row["slo_pass"] else "FAIL"
        print(
            f"  {row['configuration']}, {row['users']} users: "
            f"p95={row['p95_ms']:.2f} ms, errors={row['error_rate_pct']:.4f}% -> {status}"
        )


if __name__ == "__main__":
    main()
