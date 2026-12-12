"""MongoDB client and index definitions. Schema: docs/SCHEMA.md."""

from typing import Any

from pymongo import ASCENDING, AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

# Fail fast when Mongo is unreachable instead of waiting the default 30 s.
SERVER_SELECTION_TIMEOUT_MS = 2000

Document = dict[str, Any]

# players is absent because it is only looked up by _id, which is always indexed.
INDEXES: dict[str, list[IndexModel]] = {
    "games": [
        IndexModel([("white", ASCENDING)]),
        IndexModel([("black", ASCENDING)]),
        IndexModel([("time_control_category", ASCENDING), ("date", ASCENDING)]),
    ],
    "baselines": [
        IndexModel(
            [
                ("rating_bucket", ASCENDING),
                ("time_control_category", ASCENDING),
                ("eco", ASCENDING),
                ("color", ASCENDING),
            ],
            unique=True,
        ),
    ],
}


def create_client(uri: str) -> AsyncMongoClient[Document]:
    return AsyncMongoClient(
        uri,
        serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS,
        tz_aware=True,
    )


async def ensure_indexes(db: AsyncDatabase[Document]) -> None:
    """Create missing indexes. Idempotent, so every API instance may run it."""
    for collection, indexes in INDEXES.items():
        await db[collection].create_indexes(indexes)
