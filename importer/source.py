"""Open a PGN source as a stream of text lines.

Sources: a local `.pgn` or `.pgn.zst` file, or an http(s) URL to a `.pgn.zst`
dump. Nothing is downloaded up front: the URL is read over one HTTP stream and
decompressed on the fly, so stopping early (the `with` block ends) closes the
connection after only the bytes actually needed.
"""

import io
import urllib.request
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import BinaryIO

import zstandard

USER_AGENT = "WeakSquare/0.1 (student project; https://github.com/Keekkii/WeakSquare)"
HTTP_TIMEOUT_S = 60


def is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


@contextmanager
def open_lines(source: str) -> Iterator[Iterator[str]]:
    """Yield an iterator over the decompressed text lines of `source`."""
    with ExitStack() as stack:
        raw: BinaryIO
        if is_url(source):
            request = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
            raw = stack.enter_context(urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S))
        else:
            raw = stack.enter_context(open(source, "rb"))

        if source.endswith(".zst"):
            # Lichess dumps may contain several zstd frames; read across them.
            reader = zstandard.ZstdDecompressor().stream_reader(raw, read_across_frames=True)
            raw = stack.enter_context(reader)

        text = stack.enter_context(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
        yield iter(text)
