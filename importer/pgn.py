"""Header-only PGN parsing and conversion to `games` documents (docs/SCHEMA.md).

Move text is skipped: we never store moves, and a plain line scanner is far
faster than python-chess's full game parser.
"""

import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from typing import Any

Headers = dict[str, str]
GameDoc = dict[str, Any]

# Lichess speed categories, as defined in scalachess:
# - Estimated duration in seconds = initial + 40 * increment
#   https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Clock.scala
#   (Clock.Config.estimateTotalSeconds)
# - Thresholds (inclusive ranges of estimated seconds):
#   https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Speed.scala
#   UltraBullet 0-29, Bullet 30-179, Blitz 180-479, Rapid 480-1499,
#   Classical 1500-21599, Correspondence 21600+
# The PGN TimeControl header is "<initial>+<increment>" in seconds, or "-" for
# correspondence (no clock).
ULTRABULLET = "ultrabullet"
BULLET = "bullet"
BLITZ = "blitz"
RAPID = "rapid"
CLASSICAL = "classical"
CORRESPONDENCE = "correspondence"

_SPEED_UPPER_BOUNDS: list[tuple[int, str]] = [
    (29, ULTRABULLET),
    (179, BULLET),
    (479, BLITZ),
    (1499, RAPID),
    (21599, CLASSICAL),
]

# Categories we store; the others are skipped (see SCHEMA.md).
STORED_CATEGORIES = frozenset({BULLET, BLITZ, RAPID, CLASSICAL})

# Skip reasons, reported in the import results.
SKIP_MALFORMED = "malformed"
SKIP_ULTRABULLET = "ultrabullet"
SKIP_CORRESPONDENCE = "correspondence"
SKIP_MISSING_ELO = "missing_elo"

VALID_RESULTS = frozenset({"1-0", "0-1", "1/2-1/2"})

_TIME_CONTROL_RE = re.compile(r"^(\d+)\+(\d+)$")
# https://lichess.org/<8-char id> (older dumps) or https://lichess.org/game/<id>
# (current dumps), possibly followed by more path.
_SITE_RE = re.compile(r"^https?://lichess\.org/(?:game/)?([A-Za-z0-9]{8})(?:[/?#].*)?$")


def categorize(time_control: str) -> str:
    """Return the Lichess speed category for a PGN TimeControl value.

    Raises ValueError for values that are neither "-" nor "<int>+<int>".
    """
    if time_control == "-":
        return CORRESPONDENCE
    match = _TIME_CONTROL_RE.match(time_control)
    if match is None:
        raise ValueError(f"bad TimeControl: {time_control!r}")
    initial, increment = int(match[1]), int(match[2])
    estimated = initial + 40 * increment
    for upper, category in _SPEED_UPPER_BOUNDS:
        if estimated <= upper:
            return category
    return CORRESPONDENCE


def _parse_header_line(line: str) -> tuple[str, str] | None:
    """Parse `[Key "value"]`; return None if the line is not a header."""
    line = line.rstrip("\r\n")
    if not (line.startswith("[") and line.endswith('"]')):
        return None
    key, sep, rest = line[1:-2].partition(' "')
    if not sep or not key or " " in key:
        return None
    if "\\" in rest:
        rest = rest.replace('\\"', '"').replace("\\\\", "\\")
    return key, rest


def iter_header_blocks(lines: Iterable[str]) -> Iterator[Headers]:
    """Yield the header dict of each game; move text is skipped.

    A game's header block is a run of `[Key "value"]` lines. Everything after
    it (blank line, moves) is ignored until the next header line starts a new
    game.
    """
    headers: Headers = {}
    in_headers = False
    for line in lines:
        if line.startswith("["):
            parsed = _parse_header_line(line)
            if parsed is None:
                continue
            if not in_headers:
                if headers:
                    yield headers
                headers = {}
                in_headers = True
            headers[parsed[0]] = parsed[1]
        elif in_headers:
            in_headers = False
    if headers:
        yield headers


def _parse_elo(value: str | None) -> int | None:
    """Return the rating, None if missing/"?". Raises ValueError if garbage."""
    if value is None or value in ("", "?"):
        return None
    return int(value)


def _parse_date(date: str, time: str) -> datetime:
    return datetime.strptime(f"{date} {time}", "%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC)


def to_game_doc(headers: Headers) -> tuple[GameDoc | None, str | None]:
    """Convert PGN headers to a `games` document.

    Returns (doc, None) for an accepted game, or (None, skip_reason). Checks run
    in a fixed order, so every skipped game has exactly one reason.
    """
    site = _SITE_RE.match(headers.get("Site", ""))
    white = headers.get("White", "")
    black = headers.get("Black", "")
    result = headers.get("Result", "")
    if site is None or not white or not black or result not in VALID_RESULTS:
        return None, SKIP_MALFORMED

    try:
        category = categorize(headers.get("TimeControl", ""))
        date = _parse_date(headers.get("UTCDate", ""), headers.get("UTCTime", ""))
        white_elo = _parse_elo(headers.get("WhiteElo"))
        black_elo = _parse_elo(headers.get("BlackElo"))
    except ValueError:
        return None, SKIP_MALFORMED

    if category == ULTRABULLET:
        return None, SKIP_ULTRABULLET
    if category == CORRESPONDENCE:
        return None, SKIP_CORRESPONDENCE
    if white_elo is None or black_elo is None:
        return None, SKIP_MISSING_ELO

    return {
        "_id": site[1],
        "white": white.lower(),
        "black": black.lower(),
        "white_display": white,
        "black_display": black,
        "white_elo": white_elo,
        "black_elo": black_elo,
        "result": result,
        "time_control_category": category,
        "time_control": headers["TimeControl"],
        "eco": headers.get("ECO", "?"),
        "opening": headers.get("Opening", "?"),
        "date": date,
        "termination": headers.get("Termination", "?"),
    }, None
