# WeakSquare

WeakSquare shows amateur chess players their weak openings and time controls compared to peers in the same rating bucket. It is built on the [Lichess open database](https://database.lichess.org) (CC0).

University project for a course on data-intensive systems, by Kevin Malnar and Marko Žagar.

## Prerequisites

- Docker with Docker Compose
- On Windows: WSL 2, with the repository cloned inside the WSL file system

## Run

```bash
docker compose up --build
```

Check that it works:

```bash
curl localhost:8000/health
# {"status":"ok","mongo":"connected"}
```

API docs: <http://localhost:8000/docs>

Open a MongoDB shell:

```bash
docker compose exec mongo mongosh weaksquare
```

Stop with `docker compose down`. Adding `-v` also deletes the database.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database schema and indexes](docs/SCHEMA.md)
