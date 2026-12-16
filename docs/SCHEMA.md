# MongoDB schema

Database: `weaksquare`. Indexes are defined in `api/app/db.py` and created when the API starts.

## Shared conventions

- **Usernames** are lowercase wherever they are used as keys (`players._id`, `games.white`, `games.black`). The original casing is kept for display in `games.white_display`/`black_display` and `players.display_name`.
- **`time_control_category`** is `bullet`, `blitz`, `rapid` or `classical`. UltraBullet and Correspondence games are excluded; the importer must skip them.
- **Openings** are keyed by `eco` code (e.g. `B20`). The opening name is for display only.
- **Dates** are BSON dates in UTC.

## games

One document per game. Move text is not stored for now.

```js
{
  _id: "abcd1234",                  // Lichess game id, from the Site URL
  white: "player_one",
  black: "player_two",
  white_display: "Player_One",      // original casing, source of players.display_name
  black_display: "Player_Two",
  white_elo: 1543,
  black_elo: 1561,
  result: "1-0",                    // "1-0" | "0-1" | "1/2-1/2"
  time_control_category: "blitz",
  time_control: "300+3",            // raw PGN value
  eco: "B20",
  opening: "Sicilian Defense",
  date: ISODate("2026-01-15T18:03:11Z"),  // UTCDate + UTCTime
  termination: "Normal"
}
```

Using the Lichess id as `_id` means importing the same game twice cannot create a duplicate.

Filled by `importer/import_pgn.py` from a Lichess dump; see `importer/README.md`. `time_control_category` is derived from `TimeControl` with Lichess's rule (estimated seconds = initial + 40 × increment, thresholds from scalachess `Speed.scala`), not from `Event`.

| Index | Used by |
|---|---|
| `white` | A player's games as white |
| `black` | A player's games as black |
| `(time_control_category, date)` | Games of one time control within a date range, e.g. when recomputing baselines |

White and black need separate indexes because one index cannot serve `white = X OR black = X`. With both, MongoDB can answer each side from its own index and merge the results.

In the compound index the equality field comes first and the range field second, so a query scans only the matching date range.

## players

One document per player, with precomputed statistics.

```js
{
  _id: "player_one",
  display_name: "Player_One",
  time_controls: {
    blitz: {
      rating: 1543,
      games: 120,
      openings: {
        B20: {
          white: { games: 10, wins: 4, draws: 1, losses: 5 },
          black: { games: 22, wins: 9, draws: 2, losses: 11 }
        }
      }
    }
  },
  last_updated: ISODate("2026-01-15T18:10:00Z")
}
```

Built from `games` by `importer/build_players.py`, one aggregation pipeline ending in `$merge` (`whenMatched: replace`), so it can be re-run at any time. `rating` and `display_name` come from the player's latest game. An opening only has the colors the player actually played it with.

Statistics are embedded so a profile page needs one read, and counters can be updated in place with `$inc`. The document cannot grow without limit: there are 500 ECO codes, 4 time controls and 2 colors.

**Indexes:** only the built-in `_id` index, because profiles are looked up by username.

## baselines

Average results of all players in a rating bucket, used as the peer comparison.

```js
{
  rating_bucket: 1500,              // lower bound: 1500 means 1500–1599
  time_control_category: "blitz",
  eco: "B20",
  color: "white",                   // "white" | "black"
  games: 48211,
  win_rate: 0.48,                   // rates are 0–1, from the point of view of `color`
  draw_rate: 0.05,
  loss_rate: 0.47,
  computed_at: ISODate("2026-01-16T02:00:00Z")
}
```

The bucket comes from the rating of the player with the given `color`, so one game counts towards two baselines, possibly in different buckets.

| Index | Used by |
|---|---|
| `(rating_bucket, time_control_category, eco, color)`, unique | Looking up one baseline, and loading all openings for a bucket and time control (uses the first two fields) |

The unique constraint guarantees one baseline per key, so recomputing can safely upsert.

Built from `games` by `importer/build_baselines.py` with `$merge` on the unique key. This aggregation is a temporary stand-in; in Phase 3 a nightly Spark job replaces it.
