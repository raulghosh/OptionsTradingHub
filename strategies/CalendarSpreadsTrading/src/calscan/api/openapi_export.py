"""Write the API's OpenAPI document, the source the web UI's TypeScript types are generated from.

    uv run python -m calscan.api.openapi_export <path>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import NoReturn

from calscan.api.app import create_app
from calscan.api.deps import ApiDeps
from calscan.settings import AppConfig


def _unused(*_: object) -> NoReturn:
    raise RuntimeError("the schema export never calls the API's dependencies")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    stub = ApiDeps(
        session_factory=_unused,  # type: ignore[arg-type]
        cfg=AppConfig.load(),
        events=_unused,  # type: ignore[arg-type]
        sources=_unused,
        notify=_unused,
        credentials=_unused,
        clock=_unused,
    )
    schema = create_app(stub).openapi()
    Path(args[0]).write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
