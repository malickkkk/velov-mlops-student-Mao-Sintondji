"""Tests de l'API. Les fixtures (client, valid_payload, model_dir) sont dans conftest.py.

TODO 8 [Must] : faire passer les deux tests ci-dessous (une prédiction valide, une entrée invalide).
TODO 9 [Should] : en ajouter d'autres, par exemple :
  - /health renvoie 200 et /ready 503 quand MODEL_DIR pointe vers un dossier vide
  - un champ inconnu renvoie 422
  - un timestamp sans fuseau ("2026-10-06T08:00:00") renvoie 422
  - la prédiction est comprise entre 0 et capacity
  - (Stretch) une station jamais vue à l'entraînement ne fait pas planter l'API
"""

import json
from datetime import UTC, datetime


def test_predict_valid(client, valid_payload):
    r = client.post("/v1/predict", json=valid_payload)
    assert r.status_code == 200
    # 8 h à Lyon (+02:00) + 1 h = 7 h UTC, quel que soit le fuseau dans lequel l'API répond
    target = datetime.fromisoformat(r.json()["target_timestamp"])
    assert target == datetime(2026, 10, 6, 7, tzinfo=UTC)
    timings = json.loads(r.headers["X-Prediction-Timings-Ms"])
    assert set(timings) == {
        "dataframe_creation_ms",
        "feature_engineering_ms",
        "model_inference_ms",
        "response_building_ms",
        "postgres_persistence_ms",
        "total_ms",
    }
    assert all(value >= 0 for value in timings.values())


def test_predict_rejects_bikes_above_capacity(client, valid_payload):
    r = client.post("/v1/predict", json={**valid_payload, "bikes_available": 25})
    assert r.status_code == 422


def test_prometheus_exports_predict_bucket_and_model_version(client, valid_payload):
    assert client.post("/v1/predict", json=valid_payload).status_code == 200
    metrics = client.get("/metrics").text
    assert 'http_request_duration_seconds_bucket{handler="/v1/predict",le="0.2",method="POST"}' in metrics
    assert any(line.startswith("velov_model_info{") and 'model_version="0.0.0-test"' in line
               for line in metrics.splitlines())
