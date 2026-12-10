"""API key authentication for business endpoints."""

from __future__ import annotations

import os
import secrets

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(x_api_key: str | None = Depends(api_key_header)) -> None:
    if x_api_key is None:
        raise HTTPException(status_code=401, detail="Clé API absente")

    configured_key = os.getenv("API_KEY")
    if not configured_key:
        raise HTTPException(status_code=503, detail="API_KEY n'est pas configurée")

    if not secrets.compare_digest(
        configured_key.encode("utf-8"),
        x_api_key.encode("utf-8"),
    ):
        raise HTTPException(status_code=401, detail="Clé API invalide")
