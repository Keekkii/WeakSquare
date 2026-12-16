# importer

Streams a Lichess monthly dump into `games`, then builds `players` and `baselines` from it. Schema: [docs/SCHEMA.md](../docs/SCHEMA.md).

Everything runs in the `importer` Compose service (profile `tools`, so `docker compose up` does not start it). It uses the same Python as the API, reaches Mongo by service name, and mounts `data/` and `results/`.

```bash
docker compose up -d mongo
alias imp='docker compose run --rm --build importer'
```

## 1. Get a local sample (once)

The dumps are ~30 GB, so we stream from the URL and keep only the first games, decompressed:

```bash
imp python -m importer.fetch_sample \
  --url https://database.lichess.org/standard/lichess_db_standard_rated_2026-11.pgn.zst \
  --games 300000 --out data/sample.pgn
```

Use `data/sample.pgn` for all development, so database.lichess.org is not hit again.

## 2. Import games

```bash
imp python -m importer.import_pgn --source data/sample.pgn --max-games 200000 [--batch-size 5000]
```

`--source` is a local `.pgn`/`.pgn.zst` file or a dump URL (one HTTP stream, decompressed on the fly, closed as soon as `--max-games` accepted games are read). Re-runs are idempotent: games already stored are counted as `duplicates`.

Skipped games are counted by reason: `ultrabullet`, `correspondence`, `missing_elo` (Elo missing or `?`), and `malformed` (bad Site, missing player, result not 1-0/0-1/1/2-1/2, bad date or TimeControl).

Each run prints its stats and saves them to `results/import_<timestamp>.json`.

## 3. Build players and baselines

```bash
imp python -m importer.build_players
imp python -m importer.build_baselines   # stand-in until the Phase 3 Spark job
```

Both recompute everything from `games` and write with `$merge`, so they are safe to re-run.

## Tests and checks

```bash
imp pytest -q importer/tests                 # header parser, time control categories
imp python -m importer.check_concurrency     # needs data/sample.pgn; uses its own database
```
