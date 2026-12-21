from __future__ import annotations

from typing import Final

import httpx
from fastapi import FastAPI

from nexoflow.main import app, create_app

HTTP_OK_STATUS: Final[int] = 200
TEST_BASE_URL: Final[str] = "http://testserver"
EXPECTED_HEALTH_PAYLOAD: Final[dict[str, str]] = {
    "status": "ok",
    "service": "NexoFlow",
}


def test_create_app_builds_fastapi_instance() -> None:
    application = create_app()
    assert isinstance(application, FastAPI)


def test_app_instance_is_fastapi() -> None:
    assert isinstance(app, FastAPI)


async def test_health_endpoint_returns_ok_payload() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=TEST_BASE_URL) as client:
        response = await client.get("/health")
    assert response.status_code == HTTP_OK_STATUS
    assert response.json() == EXPECTED_HEALTH_PAYLOAD
