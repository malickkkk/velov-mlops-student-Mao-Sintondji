"""Locust workload for the existing Vélo'v single-prediction API contract."""

from locust import HttpUser, constant, task


class VelovPredictionUser(HttpUser):
    wait_time = constant(0.5)

    @task
    def predict(self) -> None:
        with self.client.post(
            "/v1/predict",
            name="/v1/predict",
            json={
                "station_id": 3,
                "timestamp": "2026-10-06T08:00:00+02:00",
                "capacity": 20,
                "bikes_available": 12,
                "temperature": 14.5,
                "is_raining": False,
            },
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")
                return

            try:
                payload = response.json()
                timings = response.headers["X-Prediction-Timings-Ms"]
            except (ValueError, KeyError) as exc:
                response.failure(f"Invalid prediction response: {exc}")
                return

            if not isinstance(payload.get("predicted_bikes"), (int, float)):
                response.failure("Response is missing numeric predicted_bikes")
                return
            if not payload.get("model_version"):
                response.failure("Response is missing model_version")
                return
            if not timings:
                response.failure("Response is missing prediction timings")
