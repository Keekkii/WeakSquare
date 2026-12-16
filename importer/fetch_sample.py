"""Save the first N games of a Lichess dump as a local, decompressed PGN.

    python -m importer.fetch_sample --url <dump .pgn.zst URL> [--games 300000] [--out data/sample.pgn]

Run this once. All development runs, tests and the concurrency check then read
the local file, so database.lichess.org is not hit again. The dump is streamed
and the connection is closed as soon as N games have been written.
"""

import argparse
import logging
import time
from pathlib import Path

from importer.source import open_lines

log = logging.getLogger("fetch_sample")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--games", type=int, default=300_000)
    parser.add_argument("--out", type=Path, default=Path("data/sample.pgn"))
    args = parser.parse_args(argv)

    tmp = args.out.with_suffix(args.out.suffix + ".part")
    games = 0
    start = time.perf_counter()
    with open_lines(args.url) as lines, tmp.open("w", encoding="utf-8", newline="") as out:
        for line in lines:
            if line.startswith("[Event "):
                if games == args.games:
                    break
                games += 1
                if games % 50_000 == 0:
                    log.info("%d games", games)
            out.write(line)
    tmp.replace(args.out)  # only a complete sample replaces the old one
    log.info(
        "wrote %d games (%.1f MB) to %s in %.1f s",
        games, args.out.stat().st_size / 1e6, args.out, time.perf_counter() - start,
    )


if __name__ == "__main__":
    main()
