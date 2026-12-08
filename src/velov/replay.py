"""Rejoue les observations d'une semaine Vélo'v via HTTPS."""

import argparse
import json
import ssl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

from velov.features import RAW_COLUMNS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--cacert", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True, help="CSV des observations à rejouer")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not args.url.startswith("https://"):
        parser.error("--url doit utiliser HTTPS")

    context = ssl.create_default_context(cafile=str(args.cacert))
    url = args.url.rstrip("/") + "/v1/predict"
    observations = pd.read_csv(args.data, usecols=RAW_COLUMNS).to_dict("records")

    def send(payload: dict) -> None:
        request = Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urlopen(request, context=context, timeout=15) as response:
            result = json.load(response)
            if result["station_id"] != payload["station_id"]:
                raise ValueError(f"Réponse incohérente pour la station {payload['station_id']}")

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for index, _ in enumerate(executor.map(send, observations), start=1):
            if index % 500 == 0:
                print(f"{index}/{len(observations)} prédictions", flush=True)
    print(f"{len(observations)} observations rejouées.")


if __name__ == "__main__":
    main()
