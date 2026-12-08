"""Export vérifié d'une version MLflow vers un dossier publiable sur S3."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from velov.train import METADATA_FILENAME, sha256_of

MODEL_NAME = "velov-availability"


def export_champion(output: Path) -> dict:
    import mlflow
    from mlflow import MlflowClient

    version = MlflowClient().get_model_version_by_alias(MODEL_NAME, "champion")
    if not version.run_id:
        raise ValueError("Le champion doit être associé à un run d'entraînement")

    with tempfile.TemporaryDirectory(prefix="velov-export-") as directory:
        package = Path(mlflow.artifacts.download_artifacts(
            run_id=version.run_id, artifact_path="package", dst_path=directory,
        ))
        metadata = json.loads((package / METADATA_FILENAME).read_text(encoding="utf-8"))
        artifact = metadata["artifact"]
        filename = artifact["file"]
        if not isinstance(filename, str) or Path(filename).name != filename or filename in ("", ".", ".."):
            raise ValueError("Nom d'artefact invalide dans metadata.json")
        model_file = package / filename
        if sha256_of(model_file) != artifact["sha256"]:
            raise ValueError("L'empreinte du modèle exporté ne correspond pas aux métadonnées")

        native = Path(mlflow.artifacts.download_artifacts(
            artifact_uri=f"models:/{MODEL_NAME}/{version.version}", dst_path=directory,
        ))
        if not (native / "MLmodel").is_file() or any((native / name).exists() for name in (filename, METADATA_FILENAME)):
            raise ValueError("Le paquet MLflow est incomplet ou entre en conflit avec le format de serving")
        metadata["registry"] = {
            "name": MODEL_NAME,
            "alias": "champion",
            "version": str(version.version),
            "run_id": version.run_id,
        }
        shutil.copytree(native, output)
        shutil.copy2(model_file, output / filename)
        (output / METADATA_FILENAME).write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    metadata = export_champion(parser.parse_args().out)
    registry = metadata["registry"]
    print(f"{registry['name']} v{registry['version']} (@champion), modèle {metadata['model_version']}")


if __name__ == "__main__":
    main()
