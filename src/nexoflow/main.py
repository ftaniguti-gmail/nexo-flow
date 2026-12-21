"""FastAPI entrypoint for the NexoFlow platform."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI
from pydantic import BaseModel

from nexoflow.config import get_settings
from nexoflow.iam.infrastructure.repositories import create_database_schema
from nexoflow.iam.infrastructure.router import router as iam_router

APPLICATION_TITLE: Final[str] = "NexoFlow API"
HEALTH_ENDPOINT_PATH: Final[str] = "/health"
DEFAULT_HEALTH_STATUS: Final[str] = "ok"


class HealthResponse(BaseModel):
    """Payload returned by the health check endpoint."""

    status: str = DEFAULT_HEALTH_STATUS
    service: str


async def read_health() -> HealthResponse:
    """Report that the API process is ready to serve requests."""
    return HealthResponse(service=get_settings().APP_NAME)


@asynccontextmanager
async def _lifespan(_application: FastAPI) -> AsyncIterator[None]:
    """Initialize shared infrastructure when the API process starts."""
    await create_database_schema()
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    application = FastAPI(title=APPLICATION_TITLE, lifespan=_lifespan)
    application.add_api_route(
        HEALTH_ENDPOINT_PATH,
        read_health,
        methods=["GET"],
        response_model=HealthResponse,
    )
    application.include_router(iam_router)
    return application


app: FastAPI = create_app()
