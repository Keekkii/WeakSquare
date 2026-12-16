# Architecture

## Current state

```
client ──> FastAPI (api) ──> MongoDB (mongo, single node)
```

- Both services run in Docker Compose and are configured through `.env`.
- The API starts once MongoDB is healthy, and creates missing indexes at startup. This is idempotent, so several instances can do it.
- `GET /health` pings MongoDB and returns 200, or 503 if it is unreachable.
- MongoDB has no authentication, so its port is published on localhost only.

## Data import

```
Lichess dump (.pgn.zst, URL or file) ──stream──> import_pgn ──insert_many──> games
games ──aggregation + $merge──> players, baselines
```

- `importer/import_pgn.py` streams the dump over one HTTP connection, decompresses it on the fly with `zstandard`, and parses only the PGN headers. It stops after `--max-games` accepted games and closes the connection, so a 30 GB dump is never downloaded whole.
- Games are written with `insert_many(ordered=False)` in batches (default 5000). Duplicate-key errors are ignored, so re-running an import is idempotent.
- **Concurrency:** two importers on the same or overlapping sources cannot create duplicates, because `_id` is the Lichess game id and MongoDB enforces its uniqueness. `players` and `baselines` are recomputed from `games` as a whole and written with `$merge`, so concurrent or repeated rebuilds converge to the same result. `importer/check_concurrency.py` demonstrates both.
- The importer is a Compose service with the `tools` profile, so `docker compose up` does not start it. It reuses the API's `app.db` for the client and indexes.
- Each run saves its counts and throughput to `results/import_<timestamp>.json`.

## Planned

| Phase | Adds |
|---|---|
| 1 | MongoDB 3-node replica set, nginx load balancer, 2–3 FastAPI instances, Locust load tests, failover test |
| 2 | Redis: cache for player profiles and baselines, Redis Stream queue for async game import from the Lichess API with a rate limiter |
| 3 | Nightly Spark batch job recomputing baselines; Prometheus and Grafana with 4 metrics |

## Extension points

- **Replica set:** add the Mongo nodes to `docker-compose.yml` and change `MONGO_URI`. The API code does not need to know the topology.
- **nginx:** nginx takes over the published port and the API is no longer published directly. The API keeps no state between requests, so it can be scaled.
- **Redis:** a new Compose service and a new connection variable in `.env`.
