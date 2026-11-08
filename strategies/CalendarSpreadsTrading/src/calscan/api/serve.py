"""Run the API: `uv run python -m calscan.api.serve`.

Loopback only, deliberately with no host option: the API has no auth yet and can trigger
snapshot runs, so it must not be reachable from another machine.
"""

from __future__ import annotations

import uvicorn

from calscan.api.app import create_app
from calscan.api.deps import build_deps
from calscan.settings import Settings

HOST = "127.0.0.1"
PORT = 8601


def main() -> None:
    uvicorn.run(create_app(build_deps(Settings.load())), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
