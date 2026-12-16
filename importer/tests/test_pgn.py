from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest
import zstandard

from importer.pgn import categorize, iter_header_blocks, to_game_doc
from importer.source import open_lines

FIXTURE = Path(__file__).parent / "fixtures" / "games.pgn"


@pytest.mark.parametrize(
    ("time_control", "expected"),
    [
        ("0+1", "bullet"),  # 0 + 40 = 40 s
        ("15+0", "ultrabullet"),
        ("29+0", "ultrabullet"),
        ("30+0", "bullet"),
        ("60+0", "bullet"),
        ("120+1", "bullet"),  # 160 s
        ("179+0", "bullet"),
        ("180+0", "blitz"),
        ("180+2", "blitz"),  # 260 s
        ("479+0", "blitz"),
        ("480+0", "rapid"),
        ("300+5", "rapid"),  # 500 s: increment pushes 5+5 into rapid
        ("900+10", "rapid"),  # 1300 s
        ("1499+0", "rapid"),
        ("1500+0", "classical"),
        ("1800+0", "classical"),
        ("10800+180", "classical"),  # 18000 s, Lichess's longest real-time clock
        ("21600+0", "correspondence"),
        ("-", "correspondence"),
    ],
)
def test_categorize(time_control: str, expected: str) -> None:
    assert categorize(time_control) == expected


@pytest.mark.parametrize("bad", ["", "?", "300", "5 min", "+3", "300+", "-1+0"])
def test_categorize_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError):
        categorize(bad)


def _parse_fixture() -> list[tuple[dict | None, str | None]]:
    with open_lines(str(FIXTURE)) as lines:
        return [to_game_doc(h) for h in iter_header_blocks(lines)]


def test_header_parser_reads_every_game() -> None:
    with open_lines(str(FIXTURE)) as lines:
        blocks = list(iter_header_blocks(lines))
    assert len(blocks) == 17
    assert blocks[0]["Site"] == "https://lichess.org/game/Abc12345"  # current format
    assert blocks[1]["Site"] == "https://lichess.org/Quote001"  # older format
    assert blocks[1]["Opening"] == 'Petrov\'s Defense: "Classical" Attack'
    assert "Site" not in blocks[13]


def test_full_document() -> None:
    doc, reason = _parse_fixture()[0]
    assert reason is None
    assert doc == {
        "_id": "Abc12345",
        "white": "magnus_fan",
        "black": "tal_lover",
        "white_display": "Magnus_Fan",
        "black_display": "tal_lover",
        "white_elo": 1543,
        "black_elo": 1561,
        "result": "1-0",
        "time_control_category": "blitz",
        "time_control": "300+3",
        "eco": "B20",
        "opening": "Sicilian Defense",
        "date": datetime(2026, 11, 1, 0, 0, 12, tzinfo=UTC),
        "termination": "Normal",
    }


def test_categories_and_skip_reasons() -> None:
    results = _parse_fixture()
    accepted = {doc["_id"]: doc["time_control_category"] for doc, _ in results if doc}
    assert accepted == {
        "Abc12345": "blitz",
        "Quote001": "rapid",
        "Bulle030": "bullet",
        "Bulle179": "bullet",
        "Blitz180": "blitz",
        "Blitz479": "blitz",
        "Rapid480": "rapid",
        "Rapid499": "rapid",
        "Class500": "classical",
        "NoMoves1": "blitz",
    }
    skipped = Counter(reason for doc, reason in results if doc is None)
    assert skipped == {
        "ultrabullet": 1,
        "correspondence": 1,
        "missing_elo": 2,
        "malformed": 3,  # missing Site, result "*", bad TimeControl
    }


def test_zst_source_matches_plain(tmp_path: Path) -> None:
    compressed = tmp_path / "games.pgn.zst"
    compressed.write_bytes(zstandard.ZstdCompressor().compress(FIXTURE.read_bytes()))
    with open_lines(str(FIXTURE)) as plain, open_lines(str(compressed)) as zst:
        assert list(iter_header_blocks(zst)) == list(iter_header_blocks(plain))
