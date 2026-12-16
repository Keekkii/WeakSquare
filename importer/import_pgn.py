"""Stream a Lichess PGN dump into the `games` collection.

    python -m importer.import_pgn --source <path-or-url> --max-games N [--batch-size B]

Idempotent and safe to run concurrently: the Lichess game id is the `_id`, so
a game that is already stored fails with a duplicate-key error, which is
ignored. Inserts are unordered, so one duplicate does not stop the rest of a
batch.
"""

import argparse
import asyncio
import json
import logging
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import BulkWriteError

from app.config import load_settings
from app.db import Document, create_client, ensure_indexes
from importer.pgn import iter_header_blocks, to_game_doc
from importer.source import open_lines

DUPLICATE_KEY = 11000
RESULTS_DIR = Path("results")

log = logging.getLogger("importer")


@dataclass
class ImportStats:
    source: str
    max_games: int
    batch_size: int
    games_read: int = 0
    accepted: int = 0
    inserted: int = 0
    duplicates: int = 0
    skipped: dict[str, int] = field(default_factory=dict)
    duration_s: float = 0.0
    games_per_sec: float = 0.0
    inserted_per_sec: float = 0.0
    started_at: str = ""


async def insert_batch(games: AsyncCollection[Document], batch: list[Document]) -> int:
    """Insert a batch, ignoring duplicates. Returns the number of new games."""
    try:
        result = await games.insert_many(batch, ordered=False)
        return len(result.inserted_ids)
    except BulkWriteError as exc:
        other = [e for e in exc.details["writeErrors"] if e["code"] != DUPLICATE_KEY]
        if other or exc.details.get("writeConcernErrors"):
            raise
        return int(exc.details["nInserted"])


async def run_import(source: str, max_games: int, batch_size: int, log_every: int) -> ImportStats:
    settings = load_settings()
    stats = ImportStats(source=source, max_games=max_games, batch_size=batch_size)
    stats.started_at = datetime.now(UTC).isoformat(timespec="seconds")
    skipped: Counter[str] = Counter()
    batch: list[Document] = []
    batches = 0
    start = time.perf_counter()

    async def flush() -> None:
        nonlocal batches
        inserted = await insert_batch(games, batch)
        stats.inserted += inserted
        stats.duplicates += len(batch) - inserted
        batch.clear()
        batches += 1
        if batches % log_every == 0:
            elapsed = time.perf_counter() - start
            log.info(
                "batch %d: read=%d accepted=%d inserted=%d duplicates=%d (%.0f games/s)",
                batches, stats.games_read, stats.accepted, stats.inserted,
                stats.duplicates, stats.games_read / elapsed,
            )

    async with create_client(settings.mongo_uri) as client:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        games = db["games"]

        with open_lines(source) as lines:
            for headers in iter_header_blocks(lines):
                stats.games_read += 1
                doc, reason = to_game_doc(headers)
                if doc is None:
                    skipped[reason or "unknown"] += 1
                    continue
                batch.append(doc)
                stats.accepted += 1
                if len(batch) >= batch_size:
                    await flush()
                if stats.accepted >= max_games:
                    break
            # Leaving the `with` closes the file or HTTP stream right away.
        if batch:
            await flush()

    stats.duration_s = round(time.perf_counter() - start, 2)
    stats.skipped = dict(sorted(skipped.items()))
    if stats.duration_s > 0:
        stats.games_per_sec = round(stats.games_read / stats.duration_s, 1)
        stats.inserted_per_sec = round(stats.inserted / stats.duration_s, 1)
    return stats


def save_results(stats: ImportStats) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = RESULTS_DIR / f"import_{stamp}.json"
    path.write_text(json.dumps(asdict(stats), indent=2) + "\n")
    return path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", required=True, help="local .pgn/.pgn.zst file or URL")
    parser.add_argument("--max-games", type=int, required=True, help="stop after N accepted games")
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--log-every", type=int, default=10, help="log progress every N batches")
    parser.add_argument("--no-save", action="store_true", help="do not write results/import_*.json")
    args = parser.parse_args(argv)
    if args.max_games < 1 or args.batch_size < 1 or args.log_every < 1:
        parser.error("--max-games, --batch-size and --log-every must be positive")
    return args


def main(argv: list[str] | None = None) -> dict[str, Any]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    stats = asyncio.run(run_import(args.source, args.max_games, args.batch_size, args.log_every))
    print(json.dumps(asdict(stats), indent=2))
    if not args.no_save:
        log.info("results saved to %s", save_results(stats))
    return asdict(stats)


if __name__ == "__main__":
    main()
