"""Aggregation pipelines that build `players` and `baselines` from `games`.

Both recompute everything from `games` and write with $merge, so they can be
re-run at any time, and two runs at the same time converge to the same result:
each output document is a pure function of `games`, and $merge replaces it
whole.
"""

from typing import Any

Pipeline = list[dict[str, Any]]

BUCKET_SIZE = 100


def _side(color: str, win: str, loss: str) -> dict[str, Any]:
    return {
        "player": f"${color}",
        "name": f"${color}_display",
        "color": color,
        "elo": f"${color}_elo",
        "win": {"$cond": [{"$eq": ["$result", win]}, 1, 0]},
        "draw": {"$cond": [{"$eq": ["$result", "1/2-1/2"]}, 1, 0]},
        "loss": {"$cond": [{"$eq": ["$result", loss]}, 1, 0]},
    }


# One document per (game, color): a game counts once for each player.
SIDES: Pipeline = [
    {
        "$project": {
            "_id": 0,
            "tc": "$time_control_category",
            "eco": 1,
            "date": 1,
            "sides": [_side("white", "1-0", "0-1"), _side("black", "0-1", "1-0")],
        }
    },
    {"$unwind": "$sides"},
]

_COUNTS = {
    "games": {"$sum": 1},
    "wins": {"$sum": "$sides.win"},
    "draws": {"$sum": "$sides.draw"},
    "losses": {"$sum": "$sides.loss"},
}


def _latest(path: str) -> dict[str, Any]:
    """Accumulator: the value of `latest` from the document with the newest date."""
    return {"$top": {"sortBy": {f"{path}.date": -1}, "output": f"${path}"}}


def players_pipeline() -> Pipeline:
    """games -> players (docs/SCHEMA.md), replacing each player document whole."""
    return SIDES + [
        # Per player, time control, opening and color.
        {
            "$group": {
                "_id": {
                    "player": "$sides.player",
                    "tc": "$tc",
                    "eco": "$eco",
                    "color": "$sides.color",
                },
                **_COUNTS,
                "latest": {
                    "$top": {
                        "sortBy": {"date": -1},
                        "output": {"date": "$date", "elo": "$sides.elo", "name": "$sides.name"},
                    }
                },
            }
        },
        # Fold colors: {white: {...}, black: {...}} (only colors actually played).
        {
            "$group": {
                "_id": {"player": "$_id.player", "tc": "$_id.tc", "eco": "$_id.eco"},
                "colors": {
                    "$push": {
                        "k": "$_id.color",
                        "v": {
                            "games": "$games",
                            "wins": "$wins",
                            "draws": "$draws",
                            "losses": "$losses",
                        },
                    }
                },
                "games": {"$sum": "$games"},
                "latest": _latest("latest"),
            }
        },
        # Per time control: total games, latest rating, openings keyed by ECO.
        {
            "$group": {
                "_id": {"player": "$_id.player", "tc": "$_id.tc"},
                "openings": {"$push": {"k": "$_id.eco", "v": {"$arrayToObject": "$colors"}}},
                "games": {"$sum": "$games"},
                "latest": _latest("latest"),
            }
        },
        # Per player: time controls keyed by category, name from the latest game.
        {
            "$group": {
                "_id": "$_id.player",
                "tcs": {
                    "$push": {
                        "k": "$_id.tc",
                        "v": {
                            "rating": "$latest.elo",
                            "games": "$games",
                            "openings": {"$arrayToObject": "$openings"},
                        },
                    }
                },
                "latest": _latest("latest"),
            }
        },
        {
            "$project": {
                "display_name": "$latest.name",
                "time_controls": {"$arrayToObject": "$tcs"},
                "last_updated": "$$NOW",
            }
        },
        {"$merge": {"into": "players", "on": "_id", "whenMatched": "replace", "whenNotMatched": "insert"}},
    ]


def _rate(field: str) -> dict[str, Any]:
    return {"$round": [{"$divide": [f"${field}", "$games"]}, 4]}


def baselines_pipeline() -> Pipeline:
    """games -> baselines (docs/SCHEMA.md), upserting on the unique baseline key.

    The bucket comes from the rating of the player of that color.
    """
    return SIDES + [
        {
            "$group": {
                "_id": {
                    "bucket": {
                        "$toInt": {
                            "$multiply": [
                                {"$floor": {"$divide": ["$sides.elo", BUCKET_SIZE]}},
                                BUCKET_SIZE,
                            ]
                        }
                    },
                    "tc": "$tc",
                    "eco": "$eco",
                    "color": "$sides.color",
                },
                **_COUNTS,
            }
        },
        {
            "$project": {
                "_id": 0,
                "rating_bucket": "$_id.bucket",
                "time_control_category": "$_id.tc",
                "eco": "$_id.eco",
                "color": "$_id.color",
                "games": 1,
                "win_rate": _rate("wins"),
                "draw_rate": _rate("draws"),
                "loss_rate": _rate("losses"),
                "computed_at": "$$NOW",
            }
        },
        {
            "$merge": {
                "into": "baselines",
                # Requires the unique index from app.db.INDEXES.
                "on": ["rating_bucket", "time_control_category", "eco", "color"],
                "whenMatched": "replace",
                "whenNotMatched": "insert",
            }
        },
    ]
