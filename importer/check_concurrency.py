"""Check that concurrent imports and rebuilds neither duplicate nor corrupt data.

    python -m importer.check_concurrency [--source data/sample.pgn]

Uses its own database (dropped first), so the main data is not touched:
1. Two importers run at the same time on overlapping parts of the same file
   (the first 60k and the first 100k accepted games).
2. players and baselines are each rebuilt twice, all four at the same time.
3. Checks the result, then rebuilds again sequentially and checks that the
   output is identical to the concurrent one.

Exits non-zero if any check fails. Results go to results/concurrency_check_*.json.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

from app.config import load_settings
from app.db import Document, create_client

DB_NAME = "weaksquare_concurrency_check"
SMALL_RUN, LARGE_RUN = 60_000, 100_000
# Small batches so the two importers interleave many times.
BATCH_SIZE = 1000


async def run_module(module: str, *args: str) -> dict[str, Any]:
    """Run `python -m module args` against DB_NAME; return its JSON stdout and timing."""
    env = {**os.environ, "MONGO_DB": DB_NAME}
    start = time.time()
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", module, *args,
        env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"{module} failed ({proc.returncode}):\n{stderr.decode()}")
    return {"output": json.loads(stdout), "start": start, "end": time.time()}


def import_args(source: str, max_games: int) -> list[str]:
    return ["--source", source, "--max-games", str(max_games),
            "--batch-size", str(BATCH_SIZE), "--log-every", "1000000", "--no-save"]


async def snapshot(db: AsyncDatabase[Document]) -> tuple[list[Document], list[Document]]:
    """Players and baselines without timestamps or generated ids, in a fixed order."""
    players = await db["players"].find({}, {"last_updated": 0}).sort("_id").to_list()
    baselines = await (
        db["baselines"]
        .find({}, {"_id": 0, "computed_at": 0})
        .sort([("rating_bucket", 1), ("time_control_category", 1), ("eco", 1), ("color", 1)])
        .to_list()
    )
    return players, baselines


async def sum_field(db: AsyncDatabase[Document], collection: str, pipeline: list[Document]) -> int:
    rows = await (await db[collection].aggregate(pipeline, allowDiskUse=True)).to_list()
    return int(rows[0]["n"]) if rows else 0


async def main(source: str) -> int:
    settings = load_settings()
    checks: dict[str, bool] = {}
    report: dict[str, Any] = {"source": source, "database": DB_NAME}

    async with create_client(settings.mongo_uri) as client:
        await client.drop_database(DB_NAME)
        db = client[DB_NAME]

        # 1. Two overlapping imports at the same time.
        small, large = await asyncio.gather(
            run_module("importer.import_pgn", *import_args(source, SMALL_RUN)),
            run_module("importer.import_pgn", *import_args(source, LARGE_RUN)),
        )
        overlap_s = min(small["end"], large["end"]) - max(small["start"], large["start"])
        s, l = small["output"], large["output"]
        games = await db["games"].count_documents({})
        dup_ids = await sum_field(db, "games", [
            {"$group": {"_id": "$_id", "c": {"$sum": 1}}},
            {"$match": {"c": {"$gt": 1}}},
            {"$count": "n"},
        ])
        report["imports"] = {
            "run_a": {k: s[k] for k in ("accepted", "inserted", "duplicates")},
            "run_b": {k: l[k] for k in ("accepted", "inserted", "duplicates")},
            "overlap_s": round(overlap_s, 2),
            "games_in_db": games,
        }
        checks["imports ran at the same time"] = overlap_s > 0
        checks["games == accepted by the larger run"] = games == l["accepted"] == LARGE_RUN
        checks["inserted (a + b) == games"] = s["inserted"] + l["inserted"] == games
        checks["no duplicate _id"] = dup_ids == 0

        # 2. Concurrent rebuilds: players x2 and baselines x2 at once.
        await asyncio.gather(
            run_module("importer.build_players"),
            run_module("importer.build_players"),
            run_module("importer.build_baselines"),
            run_module("importer.build_baselines"),
        )
        players = await db["players"].count_documents({})
        distinct_players = await sum_field(db, "games", [
            {"$project": {"p": ["$white", "$black"]}},
            {"$unwind": "$p"},
            {"$group": {"_id": "$p"}},
            {"$count": "n"},
        ])
        player_games = await sum_field(db, "players", [
            {"$project": {"t": {"$objectToArray": "$time_controls"}}},
            {"$unwind": "$t"},
            {"$group": {"_id": None, "n": {"$sum": "$t.v.games"}}},
        ])
        baselines = await db["baselines"].count_documents({})
        baseline_keys = await sum_field(db, "baselines", [
            {"$group": {"_id": ["$rating_bucket", "$time_control_category", "$eco", "$color"]}},
            {"$count": "n"},
        ])
        baseline_games = await sum_field(db, "baselines", [
            {"$group": {"_id": None, "n": {"$sum": "$games"}}},
        ])
        report["rebuilds"] = {
            "players": players,
            "distinct_players_in_games": distinct_players,
            "player_games": player_games,
            "baselines": baselines,
            "baseline_games": baseline_games,
        }
        checks["players == distinct players in games"] = players == distinct_players
        checks["sum of player games == 2 x games"] = player_games == 2 * games
        checks["one baseline per key"] = baselines == baseline_keys
        checks["sum of baseline games == 2 x games"] = baseline_games == 2 * games

        # 3. A sequential rebuild must give exactly the same output.
        concurrent = await snapshot(db)
        await run_module("importer.build_players")
        await run_module("importer.build_baselines")
        sequential = await snapshot(db)
        checks["sequential rebuild matches concurrent one"] = concurrent == sequential

    report["checks"] = checks
    report["passed"] = all(checks.values())
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    print(json.dumps(report, indent=2))

    Path("results").mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = Path("results") / f"concurrency_check_{stamp}.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{'PASSED' if report['passed'] else 'FAILED'}; saved {path}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default="data/sample.pgn")
    sys.exit(asyncio.run(main(parser.parse_args().source)))
