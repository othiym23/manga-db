"""The cover fetcher service (cover-attach D5).

    uv run --locked python scripts/fetch serve

Fetches the image at each cover_fetch request's url, for the desk page, and
records the bytes or the refusal in the same row. It never returns (the
fetcher container).

Environment: COVER_FETCH_DSN (the cover_fetcher role; required; never
printed). COVER_FETCH_ALLOW_LOOPBACK=1 lets loopback addresses through, and
COVER_FETCH_LOOPBACK_TO connects a URL on 127.0.0.1 or localhost to that host
instead: tests only, never set in deploy/compose.yaml.
"""

import argparse
import os
import sys
from pathlib import Path

# Run as a script, this folder is first on sys.path, and its queue.py would
# shadow the standard library's queue: import the package from its parent.
HERE = Path(__file__).resolve().parent
if sys.path and Path(sys.path[0]).resolve() == HERE:
    sys.path[0] = str(HERE.parent)

from fetch import queue  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fetch", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="fetch cover_fetch requests until stopped")
    parser.parse_args(argv)

    dsn = os.environ.get("COVER_FETCH_DSN")
    if not dsn:
        print("COVER_FETCH_DSN is not set", file=sys.stderr)
        return 2
    queue.serve(
        dsn,
        allow_loopback=os.environ.get("COVER_FETCH_ALLOW_LOOPBACK") == "1",
        loopback_to=os.environ.get("COVER_FETCH_LOOPBACK_TO") or None,
    )


if __name__ == "__main__":
    sys.exit(main())
