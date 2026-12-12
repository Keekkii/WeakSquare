# Architecture

## Current state

```
client ──> FastAPI (api) ──> MongoDB (mongo, single node)
```

- Both services run in Docker Compose and are configured through `.env`.
- The API starts once MongoDB is healthy, and creates missing indexes at startup. This is idempotent, so several instances can do it.
- `GET /health` pings MongoDB and returns 200, or 503 if it is unreachable.
- MongoDB has no authentication, so its port is published on localhost only.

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
