# WeakSquare

Chess analytics web app built on the Lichess open database (monthly PGN dumps from database.lichess.org, CC0). It shows amateur players their weak openings and time controls compared to peers in the same rating bucket.

University project for a course on data-intensive systems, by Kevin Malnar and Marko Žagar. The grade is about data systems, reliability, scalability and measurement, **not** chess logic. Keep chess features simple.

## Phase plan

Build only what the current task asks for; do not start later phases early.

- **Setup (done):** single MongoDB node, one FastAPI service, schema and indexes
- **Phase 1:** MongoDB 3-node replica set, nginx load balancer, 2–3 FastAPI instances, load tests with Locust, failover test
- **Phase 2:** Redis as cache for player profiles/baselines, plus a Redis Stream queue for async game import from the Lichess API (with rate limiter)
- **Phase 3:** one nightly Spark batch job recomputing baselines; Prometheus + Grafana with 4 metrics

## How to run

```bash
cp .env.example .env    # first time only
docker compose up --build
curl localhost:8000/health
```

## Layout

- `api/`: FastAPI app; indexes are defined in `api/app/db.py`
- `importer/`: PGN importer, players/baselines rebuild scripts, concurrency check; usage in `importer/README.md`
- `loadtests/`: Locust tests (placeholder)
- `results/`: benchmark outputs, committed
- `data/`: local Lichess dumps, gitignored
- `docs/`: `SCHEMA.md` and `ARCHITECTURE.md`; update them together with the code

## Conventions

- Python 3.12 with type hints
- Async MongoDB access through PyMongo's `AsyncMongoClient` (Motor is deprecated)
- Configuration through `.env`; add every new variable to `.env.example`
- Small, focused commits with conventional commit messages (`feat:`, `fix:`, `docs:`, `chore:`)
- Never add Co-Authored-By, 'Generated with Claude', session URLs or any AI attribution to commit messages or PR descriptions.
