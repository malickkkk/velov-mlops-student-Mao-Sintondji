"""Vérifie le démarrage S3 sans connexion AWS."""

import json
from pathlib import Path
from shutil import copyfile

import boto3
import pytest
from fastapi.testclient import TestClient

from velov.api.main import app


@pytest.mark.parametrize("corrupt", [False, True])
def test_serves_s3_model_after_checksum_verification(monkeypatch, model_dir, valid_payload, api_key, corrupt):
    metadata = json.loads((model_dir / "metadata.json").read_text())
    filename = metadata["artifact"]["file"]
    downloads = []

    class S3:
        def download_file(self, bucket, key, destination):
            assert bucket == "velov-models-example"
            downloads.append(key)
            source = {"models/v1/metadata.json": "metadata.json", f"models/v1/{filename}": filename}[key]
            copyfile(model_dir / source, destination)
            if corrupt and source == filename:
                Path(destination).write_bytes(b"corrupted")

    monkeypatch.setattr(boto3, "client", lambda service: S3())
    monkeypatch.setenv("MODEL_URI", "s3://velov-models-example/models/v1/")
    monkeypatch.setenv("MODEL_DIR", str(model_dir))
    monkeypatch.setenv("API_KEY", api_key)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert downloads == ["models/v1/metadata.json", f"models/v1/{filename}"]
        if corrupt:
            assert client.get("/ready").status_code == 503
        else:
            assert client.get("/ready").json()["model_version"] == metadata["model_version"]
            assert client.post(
                "/v1/predict",
                json=valid_payload,
                headers={"X-API-Key": api_key},
            ).status_code == 200
