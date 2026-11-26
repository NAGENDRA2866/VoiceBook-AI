import hmac
import os

from fastapi import Header, HTTPException


def require_api_access(authorization: str | None = Header(default=None)):
    expected = os.getenv("API_ACCESS_TOKEN")
    if not expected:
        if os.getenv("APP_ENV", "development").lower() == "production":
            raise HTTPException(status_code=503, detail="API_ACCESS_TOKEN is not configured.")
        return

    provided = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="A valid bearer token is required.")
