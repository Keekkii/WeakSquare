"""Shared runner for the players/baselines rebuild scripts."""

import asyncio
import json
import time
from typing import Any

from app.config import load_settings
from app.db import create_client, ensure_indexes
from importer.pipelines import Pipeline


async def _run(collection: str, pipeline: Pipeline) -> dict[str, Any]:
    settings = load_settings()
    async with create_client(settings.mongo_uri) as client:
        db = client[settings.mongo_db]
        # $merge on the baseline key needs its unique index to exist.
        await ensure_indexes(db)
        start = time.perf_counter()
        cursor = await db["games"].aggregate(pipeline, allowDiskUse=True)
        await cursor.to_list()  # $merge returns no documents; this runs it
        duration = time.perf_counter() - start
        return {
            "collection": collection,
            "games": await db["games"].estimated_document_count(),
            "documents": await db[collection].count_documents({}),
            "duration_s": round(duration, 2),
        }


def run(collection: str, pipeline: Pipeline) -> None:
    print(json.dumps(asyncio.run(_run(collection, pipeline))))
