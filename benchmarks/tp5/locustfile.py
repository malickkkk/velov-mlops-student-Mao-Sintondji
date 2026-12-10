"""Charge et mesures de POST /v1/predict sur le contrat Vélo'v."""

import csv
import json
import math
import os
from datetime import datetime
from time import perf_counter

from locust import HttpUser, constant, events, task

PAYLOAD = {
    "station_id": 3,
    "timestamp": "2026-10-06T08:00:00+02:00",
    "capacity": 20,
    "bikes_available": 12,
    "temperature": 14.5,
    "is_raining": False,
}
STAGES = (
    "dataframe_creation_ms",
    "feature_engineering_ms",
    "model_inference_ms",
    "response_building_ms",
    "postgres_persistence_ms",
    "total_ms",
)

measurement_started = None


@events.spawning_complete.add_listener
def start_measurement(user_count, **kwargs):
    global measurement_started
    measurement_started = perf_counter()


@events.init.add_listener
def record_requests(environment, **kwargs):
    output = os.getenv("TP5_REQUESTS_CSV")
    if not output:
        return

    file = open(output, "x", newline="", encoding="utf-8")
    writer = csv.writer(file)
    writer.writerow(("steady", "elapsed_at_completion_s", "latency_ms", "error", *STAGES))

    @environment.events.request.add_listener
    def record(name, response_time, context, exception, **kwargs):
        if name == "/v1/predict":
            timings = context.get("timings", {})
            elapsed = perf_counter() - measurement_started if context["steady"] else ""
            writer.writerow((
                int(context["steady"]),
                elapsed,
                response_time,
                str(exception) if exception else "",
                *(timings.get(stage, "") for stage in STAGES),
            ))

    @environment.events.quitting.add_listener
    def close_file(environment, **kwargs):
        file.close()


class VelovPredictionUser(HttpUser):
    wait_time = constant(0.5)

    def on_start(self) -> None:
        api_key = os.getenv("VELOV_API_KEY") or os.getenv("API_KEY")
        if not api_key:
            raise RuntimeError("Définir VELOV_API_KEY pour envoyer les requêtes Locust")
        self.client.headers.update({"X-API-Key": api_key})

        ca_bundle = os.getenv("VELOV_CA_BUNDLE")
        if ca_bundle:
            self.client.verify = ca_bundle

    @task
    def predict(self) -> None:
        context = {"steady": measurement_started is not None}
        with self.client.post(
            "/v1/predict",
            name="/v1/predict",
            json=PAYLOAD,
            timeout=10,
            context=context,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(str(getattr(response, "error", None) or f"HTTP {response.status_code}"))
                return

            try:
                payload = response.json()
                timings = json.loads(response.headers["X-Prediction-Timings-Ms"])
                prediction = payload["predicted_bikes"]
                if (
                    payload["station_id"] != PAYLOAD["station_id"]
                    or datetime.fromisoformat(payload["target_timestamp"])
                    != datetime.fromisoformat("2026-10-06T07:00:00Z")
                    or type(prediction) not in (int, float)
                    or not 0 <= prediction <= PAYLOAD["capacity"]
                    or not isinstance(payload["model_version"], str)
                    or not payload["model_version"]
                ):
                    raise ValueError("Champs de prédiction invalides")
                if any(
                    type(timings[stage]) not in (int, float)
                    or not math.isfinite(timings[stage])
                    or timings[stage] < 0
                    for stage in STAGES
                ):
                    raise ValueError("Chronos invalides")
            except (ValueError, KeyError, TypeError) as exc:
                response.failure(f"Réponse invalide : {exc}")
                return

            response.request_meta["context"]["timings"] = timings
