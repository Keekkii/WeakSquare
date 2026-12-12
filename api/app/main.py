"""WeakSquare API."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from pymongo.errors import PyMongoError

from app.config import load_settings
from app.db import create_client, ensure_indexes

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = load_settings()
    async with create_client(settings.mongo_uri) as client:
        await ensure_indexes(client[settings.mongo_db])
        app.state.mongo = client
        yield


app = FastAPI(title="WeakSquare", lifespan=lifespan)


@app.get("/health")
async def health(request: Request, response: Response) -> dict[str, str]:
    """Return 200 if MongoDB answers a ping, otherwise 503."""
    try:
        await request.app.state.mongo.admin.command("ping")
    except PyMongoError as exc:
        logger.warning("MongoDB ping failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "mongo": "unreachable"}
    return {"status": "ok", "mongo": "connected"}
